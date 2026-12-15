"""Persistent Windows CLI worker and minimal stdio MCP adapter. No third-party Python dependencies."""

import argparse, contextlib, ctypes, hashlib, json, os, pathlib, re, sqlite3, subprocess, sys, time, uuid, threading

ROOT = pathlib.Path(__file__).resolve().parent
ACTIVE = {"queued", "running", "cancel_requested"}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def now():
    return time.time()


def atomic(path, value):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + str(uuid.uuid4()) + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        k.OpenProcess.restype = ctypes.c_void_p
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.OpenProcess(0x100000, False, int(pid))
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 258
        finally:
            k.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


class Gateway:
    def __init__(self, config_file=ROOT / "config.json"):
        self.config_file = pathlib.Path(config_file).resolve()
        self.cfg = json.loads(self.config_file.read_text(encoding="utf-8-sig"))
        self.state = pathlib.Path(self.cfg["state_dir"]).resolve()
        self.state.mkdir(parents=True, exist_ok=True)
        self.db = self.state / "tasks.sqlite"
        with self.conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,k TEXT UNIQUE,fp TEXT,workspace TEXT,state TEXT,doc TEXT)"
            )

    @contextlib.contextmanager
    def conn(self):
        c = sqlite3.connect(self.db, timeout=20)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def read(self, c, id):
        r = c.execute("SELECT doc FROM tasks WHERE id=?", (id,)).fetchone()
        if not r:
            raise ValueError("Unknown task_id")
        return json.loads(r[0])

    def save(self, c, t):
        t["updated_at"] = now()
        c.execute(
            "UPDATE tasks SET state=?,doc=? WHERE id=?",
            (t["state"], json.dumps(t, ensure_ascii=False), t["task_id"]),
        )

    def change(self, id, fn):
        with self.conn() as c:
            t = self.read(c, id)
            fn(t)
            self.save(c, t)
            return t

    def workspace(self, value):
        p = pathlib.Path(value).resolve(strict=True)
        if not p.is_dir() or not any(
            p.is_relative_to(pathlib.Path(r).resolve())
            for r in self.cfg["allowed_roots"]
        ):
            raise ValueError("Workspace escapes allowed roots or is not a directory")
        return p

    def input_bytes(self, value):
        p = pathlib.Path(value).resolve(strict=True)
        if not p.is_file() or not any(
            p.is_relative_to(pathlib.Path(r).resolve())
            for r in self.cfg["allowed_roots"]
        ):
            raise ValueError("Input escapes authorized roots")
        return p.read_bytes()

    def check_busy(self, c, workspace, exclude=""):
        for row in c.execute(
            "SELECT workspace FROM tasks WHERE id<>? AND state IN ('queued','running','cancel_requested','uncertain','needs_review')",
            (exclude,),
        ):
            p = pathlib.Path(row[0])
            if workspace.is_relative_to(p) or p.is_relative_to(workspace):
                raise ValueError(
                    "Workspace already has an active task or pending review; query it first"
                )

    def outputs(self, workspace, names, read=False):
        out = []
        for n in names:
            if (
                not n
                or pathlib.Path(n).anchor
                or ":" in n
                or ".." in pathlib.Path(n).parts
            ):
                raise ValueError("Artifact escapes workspace; use relative paths")
            p = (workspace / n).resolve()
            if not p.is_relative_to(workspace):
                raise ValueError("Artifact escapes workspace")
            item = {"path": str(p)}
            if read:
                if not p.is_file():
                    raise ValueError("Missing artifact: " + str(p))
                data = p.read_bytes()
                item.update(bytes=len(data), sha256=sha(data))
            out.append(item)
        return out

    def launch(self, t):
        try:
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "gateway.py"),
                    "--config",
                    str(self.config_file),
                    "worker",
                    t["task_id"],
                    str(t["round"]),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=ROOT,
                creationflags=0x08000000 if os.name == "nt" else 0,
                start_new_session=os.name != "nt",
            )
            threading.Thread(target=child.wait, daemon=True).start()
        except Exception as e:
            self.change(
                t["task_id"],
                lambda x: x.update(
                    state="failed", error="WORKER_START_FAILED: " + str(e)
                ),
            )

    def submit(
        self,
        requirement_file,
        workspace,
        artifacts,
        idempotency_key,
        timeout_seconds=900,
    ):
        workspace = self.workspace(workspace)
        data = self.input_bytes(requirement_file)
        data.decode("utf-8-sig")
        self.outputs(workspace, artifacts)
        if not isinstance(artifacts, list) or not idempotency_key.strip():
            raise ValueError("Missing idempotency key")
        if not data.strip() or not artifacts:
            raise ValueError("Nonempty requirement and expected artifact list required")
        if not 5 <= timeout_seconds <= 7200:
            raise ValueError("timeout_seconds must be 5..7200")
        fp = sha(
            json.dumps(
                [str(workspace).casefold(), sha(data), artifacts, timeout_seconds],
                ensure_ascii=False,
            ).encode()
        )
        with self.conn() as c:
            r = c.execute(
                "SELECT fp,doc FROM tasks WHERE k=?", (idempotency_key,)
            ).fetchone()
            if r:
                if r[0] != fp:
                    raise ValueError("Idempotency key already used for different input")
                return json.loads(r[1])
            self.check_busy(c, workspace)
            id = "wb-" + str(uuid.uuid4())
            directory = self.state / id
            directory.mkdir()
            (directory / "requirements.utf8").write_bytes(data)
            t = {
                "task_id": id,
                "workspace": str(workspace),
                "state": "queued",
                "round": 1,
                "session_id": str(uuid.uuid4()),
                "session_verified": False,
                "requirement_sha256": sha(data),
                "requirement_bytes": len(data),
                "expected_artifacts": artifacts,
                "artifacts": [],
                "timeout_seconds": timeout_seconds,
                "created_at": now(),
                "updated_at": now(),
                "backend_kind": self.cfg.get("backend_kind", "OFFICIAL_CODEBUDDY_CLI"),
                "worker_pid": None,
                "error": None,
                "summary": "",
            }
            c.execute(
                "INSERT INTO tasks VALUES(?,?,?,?,?,?)",
                (
                    id,
                    idempotency_key,
                    fp,
                    str(workspace),
                    t["state"],
                    json.dumps(t, ensure_ascii=False),
                ),
            )
        self.launch(t)
        return t

    def status(self, task_id):
        with self.conn() as c:
            t = self.read(c, task_id)
            if (
                t["state"] in {"running", "cancel_requested"}
                and not alive(t.get("worker_pid"))
            ) or (t["state"] == "queued" and now() - t["updated_at"] > 30):
                t.update(
                    state="uncertain",
                    error="WORKER_LOST: inspect CLI session and artifacts; automatic replay is disabled",
                )
                self.save(c, t)
            return t

    def wait(self, task_id, seconds=50):
        end = now() + min(max(seconds, 0), 55)
        while True:
            t = self.status(task_id)
            if t["state"] not in ACTIVE or now() >= end:
                return t
            time.sleep(0.25)

    def rework(self, task_id, feedback_file):
        data = self.input_bytes(feedback_file)
        data.decode("utf-8-sig")
        if not data.strip():
            raise ValueError("Nonempty feedback required")
        with self.conn() as c:
            t = self.read(c, task_id)
            if t.get("feedback_sha256") == sha(data):
                return t
            if t["state"] not in {"needs_review", "failed", "blocked"}:
                raise ValueError(
                    "Task is active, accepted, or uncertain; inspect it before rework"
                )
            self.check_busy(c, self.workspace(t["workspace"]), task_id)
            if t["round"] >= 6:
                raise ValueError("Five rework rounds exhausted")
            t.update(
                round=t["round"] + 1,
                state="queued",
                worker_pid=None,
                error=None,
                artifacts=[],
                summary="",
                logs=None,
                tool_calls=[],
                feedback_sha256=sha(data),
            )
            rd = self.state / task_id / ("round-" + str(t["round"]))
            rd.mkdir()
            (rd / "feedback.utf8").write_bytes(data)
            self.save(c, t)
        self.launch(t)
        return t

    def accept(self, task_id, note, evidence):
        with self.conn() as c:
            t = self.read(c, task_id)
            if t["state"] != "needs_review":
                raise ValueError("Task must be needs_review before acceptance")
            if (
                not isinstance(evidence, list)
                or not note.strip()
                or not evidence
                or not all(isinstance(e, str) and e.strip() for e in evidence)
            ):
                raise ValueError("Independent verification evidence required")
            current = self.outputs(
                pathlib.Path(t["workspace"]), t["expected_artifacts"], True
            )
            if current != t["artifacts"]:
                raise ValueError(
                    "Artifact changed since execution; review current content before accepting"
                )
            t.update(
                state="accepted", review_note=note, evidence=evidence, accepted_at=now()
            )
            self.save(c, t)
            return t

    def cancel(self, task_id):
        def fn(t):
            if t["state"] in ACTIVE or t["state"] == "needs_review":
                atomic(self.state / task_id / "cancel.json", {"requested_at": now()})
                t["state"] = (
                    "cancelled"
                    if t["state"] in {"queued", "needs_review"}
                    else "cancel_requested"
                )

        return self.change(task_id, fn)

    def environment(self):
        e = os.environ.copy()
        for k in list(e):
            if (
                k.upper()
                in {
                    "HTTP_PROXY",
                    "HTTPS_PROXY",
                    "ALL_PROXY",
                    "NO_PROXY",
                    "NODE_OPTIONS",
                    "NODE_PATH",
                    "ELECTRON_RUN_AS_NODE",
                }
                or k.upper().startswith(
                    (
                        "CODEBUDDY_",
                        "WORKBUDDY_",
                        "GH_",
                        "GITHUB_",
                        "OPENAI_",
                        "ANTHROPIC_",
                    )
                )
                or k.upper().endswith(("_SECRET", "_TOKEN", "_API_KEY", "_PASSWORD"))
            ):
                e.pop(k, None)
        e.update(
            CODEBUDDY_CONFIG_DIR=self.cfg["profile_dir"],
            CODEBUDDY_DISABLE_IDE="1",
            CODEBUDDY_DISABLE_AUTO_MEMORY="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONIOENCODING="utf-8",
        )
        return e

    def worker(self, task_id, round_number):
        with self.conn() as c:
            t = self.read(c, task_id)
            if t["round"] != round_number or t["state"] != "queued":
                return
            t.update(state="running", worker_pid=os.getpid(), started_at=now())
            self.save(c, t)
        rd = self.state / task_id / ("round-" + str(round_number))
        rd.mkdir(exist_ok=True)
        try:
            source = (self.state / task_id / "requirements.utf8").read_bytes()
            if sha(source) != t["requirement_sha256"]:
                raise ValueError("Requirement snapshot hash mismatch")
            feedback = (rd / "feedback.utf8").read_bytes() if round_number > 1 else b""
            if feedback and sha(feedback) != t["feedback_sha256"]:
                raise ValueError("Feedback snapshot hash mismatch")
            if round_number > 1 and not feedback:
                raise ValueError("Missing feedback")
            if str(self.workspace(t["workspace"])) != t["workspace"]:
                raise ValueError("Workspace changed")
            header = (
                "Work in "
                + t["workspace"]
                + ". Create the requested outputs. Do not delete files, use the network, delegate, publish, or change settings. Use scoped_python/run_python for local Python. Never use Bash or PowerShell.\nRequirements:\n"
            ).encode()
            prompt = (
                header
                + source
                + (
                    b"\nReview feedback (supersedes conflicting requirements):\n"
                    + feedback
                    if feedback
                    else b""
                )
                + b"\nReport outputs, checks and open questions briefly."
            )
            (rd / "stdin.utf8").write_bytes(prompt)
            atomic(
                rd / "packet.json",
                {
                    "requirement_sha256": sha(source),
                    "stdin_sha256": sha(prompt),
                    "stdin_bytes": len(prompt),
                    "session_id": t["session_id"],
                    "resume": t["session_verified"],
                    "backend_kind": t["backend_kind"],
                },
            )
            worker_mcp = {
                "mcpServers": {
                    "scoped_python": {
                        "command": sys.executable,
                        "args": [
                            "-B",
                            str(ROOT / "worker_tools.py"),
                            "mcp",
                            t["workspace"],
                        ],
                        "env": {
                            "PYTHONIOENCODING": "utf-8",
                            "PYTHONDONTWRITEBYTECODE": "1",
                        },
                        "defer_loading": False,
                    }
                }
            }
            args = list(self.cfg["command"]) + [
                "-p",
                "--output-format",
                "stream-json",
                "--verbose",
                "--max-turns",
                str(self.cfg.get("max_turns", 16)),
                "--strict-mcp-config",
                "--mcp-config",
                json.dumps(worker_mcp, ensure_ascii=False),
                "--permission-mode",
                "acceptEdits",
            ]
            args += [
                "--resume" if t["session_verified"] else "--session-id",
                t["session_id"],
            ]
            if self.cfg.get("model"):
                args += ["--model", self.cfg["model"]]
            args += ["--effort", self.cfg.get("effort", "low")]
            args += [
                "--tools",
                "Read,Write,Edit,Glob,Grep,NoDefer(mcp__scoped_python__run_python)",
                "--disallowedTools",
                "PowerShell",
                "Bash",
                "--allowedTools",
                "Read",
                "Write",
                "Edit",
                "Glob",
                "Grep",
                "mcp__scoped_python__run_python",
            ]
            with (
                (rd / "stdin.utf8").open("rb") as inp,
                (rd / "stdout.jsonl").open("wb") as out,
                (rd / "stderr.log").open("wb") as err,
            ):
                child = subprocess.Popen(
                    args,
                    stdin=inp,
                    stdout=out,
                    stderr=err,
                    cwd=t["workspace"],
                    env=self.environment(),
                    creationflags=0x08000000 if os.name == "nt" else 0,
                )
                atomic(
                    rd / "process.json",
                    {
                        "worker_pid": os.getpid(),
                        "cli_pid": child.pid,
                        "session_id": t["session_id"],
                        "started_at": now(),
                    },
                )
                deadline = now() + t["timeout_seconds"]
                stopped = None
                while child.poll() is None:
                    if (
                        self.state / task_id / "cancel.json"
                    ).exists() or now() > deadline:
                        stopped = (
                            "cancelled"
                            if (self.state / task_id / "cancel.json").exists()
                            else "timeout"
                        )
                        if os.name == "nt":
                            subprocess.run(
                                ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                                capture_output=True,
                                creationflags=0x08000000,
                            )
                        else:
                            child.terminate()
                        child.wait(timeout=15)
                        break
                    time.sleep(0.2)
            if stopped:
                raise ValueError(
                    stopped.upper()
                    + ": partial artifacts may remain; no replay performed"
                )
            result = None
            tool_calls = []
            model = None
            with (rd / "stdout.jsonl").open(encoding="utf-8", errors="strict") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("type") == "system" and r.get("subtype") == "init":
                        model = r.get("model")
                    if r.get("type") == "assistant":
                        tool_calls += [
                            p.get("name")
                            for p in r.get("message", {}).get("content", [])
                            if isinstance(p, dict) and p.get("type") == "tool_use"
                        ]
                    if r.get("type") == "result":
                        result = r
            if result is None:
                raw = (rd / "stdout.jsonl").read_text(
                    encoding="utf-8", errors="replace"
                ) + (rd / "stderr.log").read_text(encoding="utf-8", errors="replace")
                if re.search(
                    r"Authentication required|Please use /login|not logged in",
                    raw,
                    re.I,
                ):
                    raise PermissionError("AUTH_REQUIRED: complete official CLI login")
                raise ValueError(
                    "MISSING_RESULT: zero exit code or plain text does not prove completion"
                )
            atomic(rd / "result.json", result)
            if result.get("session_id") != t["session_id"]:
                raise ValueError("SESSION_MISMATCH: refusing to rebind the task")
            self.change(
                task_id,
                lambda x: x.update(session_verified=True)
                if x["round"] == round_number
                else None,
            )
            if (
                child.returncode != 0
                or result.get("is_error")
                or result.get("subtype") != "success"
            ):
                raise ValueError(
                    "CLI_FAILED: "
                    + str(result.get("result", result.get("subtype")))[:800]
                )
            if result.get("permission_denials"):
                raise PermissionError("PERMISSION_DENIED: inspect full result.json")
            artifacts = self.outputs(
                pathlib.Path(t["workspace"]), t["expected_artifacts"], True
            )
            atomic(rd / "artifacts.json", artifacts)

            def finish(x):
                if x["round"] != round_number or x["state"] not in ACTIVE:
                    raise ValueError("Late worker cannot overwrite a newer task state")
                if x["state"] == "cancel_requested":
                    raise ValueError("CANCELLED: inspect partial outputs")
                x.update(
                    state="needs_review",
                    session_verified=True,
                    artifacts=artifacts,
                    summary=str(result.get("result", ""))[:1500],
                    summary_truncated=len(str(result.get("result", ""))) > 1500,
                    model=model,
                    usage=result.get("usage"),
                    tool_calls=tool_calls,
                    finished_at=now(),
                    error=None,
                    logs=str(rd),
                )

            self.change(task_id, finish)
        except Exception as e:
            uncertain = "child" in locals() and child.poll() is None

            def fail(x):
                if x["round"] == round_number and x["state"] in ACTIVE:
                    x.update(
                        state="uncertain"
                        if uncertain
                        else "blocked"
                        if isinstance(e, PermissionError)
                        else (
                            "cancelled" if str(e).startswith("CANCELLED") else "failed"
                        ),
                        error=str(e),
                        logs=str(rd),
                        finished_at=now(),
                    )

            self.change(task_id, fail)

    def brief(self, t):
        return {
            k: t.get(k)
            for k in [
                "task_id",
                "state",
                "round",
                "session_id",
                "session_verified",
                "backend_kind",
                "workspace",
                "requirement_sha256",
                "artifacts",
                "summary",
                "summary_truncated",
                "error",
                "logs",
                "model",
                "tool_calls",
            ]
        }

    def call(self, name, a):
        if name == "workbuddy_submit":
            return self.brief(self.submit(**a))
        if name == "workbuddy_status":
            return self.brief(self.status(**a))
        if name == "workbuddy_wait":
            return self.brief(self.wait(**a))
        if name == "workbuddy_rework":
            return self.brief(self.rework(**a))
        if name == "workbuddy_accept":
            return self.brief(self.accept(**a))
        if name == "workbuddy_cancel":
            return self.brief(self.cancel(**a))
        raise ValueError("Unknown tool")


def tools():
    def spec(name, description, properties, required):
        return {
            "name": name,
            "description": description,
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        }

    string = {"type": "string"}
    task = {"task_id": string}
    return [
        spec(
            "workbuddy_submit",
            "Delegate a file-based requirement to the Windows CLI worker. Execution completion requires independent review.",
            {
                "requirement_file": string,
                "workspace": string,
                "artifacts": {"type": "array", "items": string, "minItems": 1},
                "idempotency_key": string,
                "timeout_seconds": {"type": "integer", "minimum": 5, "maximum": 7200},
            },
            ["requirement_file", "workspace", "artifacts", "idempotency_key"],
        ),
        spec(
            "workbuddy_status",
            "Read durable task state without resubmitting.",
            task,
            ["task_id"],
        ),
        spec(
            "workbuddy_wait",
            "Wait up to 55 seconds without model polling.",
            {**task, "seconds": {"type": "number", "minimum": 0, "maximum": 55}},
            ["task_id"],
        ),
        spec(
            "workbuddy_rework",
            "Continue the original CLI session with feedback from a UTF-8 file.",
            {**task, "feedback_file": string},
            ["task_id", "feedback_file"],
        ),
        spec(
            "workbuddy_accept",
            "Accept only after independent inspection. Artifact hashes must still match.",
            {
                **task,
                "note": string,
                "evidence": {"type": "array", "items": string, "minItems": 1},
            },
            ["task_id", "note", "evidence"],
        ),
        spec(
            "workbuddy_cancel",
            "Request termination of this worker subprocess. Existing files are preserved.",
            task,
            ["task_id"],
        ),
    ]


def mcp(g):
    for line in sys.stdin:
        try:
            r = json.loads(line)
            id = r.get("id")
            method = r.get("method")
            p = r.get("params", {})
            if id is None:
                continue
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "workbuddy-windows", "version": "0.1.0"},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": tools()}
            elif method == "tools/call":
                try:
                    result = {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(
                                    g.call(p["name"], p.get("arguments", {})),
                                    ensure_ascii=False,
                                ),
                            }
                        ]
                    }
                except Exception as e:
                    result = {
                        "isError": True,
                        "content": [{"type": "text", "text": str(e)}],
                    }
            else:
                print(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": id,
                            "error": {"code": -32601, "message": "Method not found"},
                        }
                    ),
                    flush=True,
                )
                continue
            print(
                json.dumps(
                    {"jsonrpc": "2.0", "id": id, "result": result}, ensure_ascii=False
                ),
                flush=True,
            )
        except Exception as e:
            print(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32603, "message": str(e)},
                    }
                ),
                flush=True,
            )


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=str(ROOT / "config.json"))
    p.add_argument("mode", choices=["mcp", "worker", "call"])
    p.add_argument("args", nargs="*")
    a = p.parse_args()
    g = Gateway(a.config)
    if a.mode == "mcp":
        mcp(g)
    elif a.mode == "worker":
        g.worker(a.args[0], int(a.args[1]))
    else:
        arg = json.loads(pathlib.Path(a.args[1]).read_text(encoding="utf-8-sig"))
        print(json.dumps(g.call(a.args[0], arg), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
