"""Directory-scoped Python MCP tool. Denies deletion, external file I/O, networking and subprocesses."""

import argparse, ast, base64, builtins, collections, contextlib, csv, datetime, decimal, functools, hashlib, io, itertools, json, math, os, pathlib, re, statistics, subprocess, sys, unicodedata

ALLOWED = {
    "pathlib",
    "csv",
    "json",
    "decimal",
    "hashlib",
    "io",
    "math",
    "re",
    "statistics",
    "datetime",
    "collections",
    "itertools",
    "functools",
    "base64",
    "unicodedata",
}
FORBIDDEN = {
    "exec",
    "eval",
    "compile",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
    "breakpoint",
    "input",
    "help",
    "os",
    "sys",
    "subprocess",
    "socket",
    "ctypes",
    "builtins",
    "modules",
    "unlink",
    "rmdir",
    "remove",
    "rename",
    "replace",
    "rmtree",
}


def guarded(workspace, code):
    workspace = pathlib.Path(workspace).resolve(strict=True)
    if len(code.encode("utf-8")) > 131072:
        raise ValueError("Python code exceeds 128 KiB; write deliverables to files")
    tree = ast.parse(code)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            names = (
                [x.name for x in n.names] if isinstance(n, ast.Import) else [n.module]
            )
            if any(x not in ALLOWED for x in names):
                raise PermissionError("Import outside the allowed standard-library set")
            if isinstance(n, ast.ImportFrom) and any(
                x.name in FORBIDDEN or x.name.startswith("_") or x.name == "*"
                for x in n.names
            ):
                raise PermissionError("Unsafe import attribute")
        if isinstance(n, ast.Name) and (
            n.id in FORBIDDEN or n.id.startswith("_") and n.id != "__name__"
        ):
            raise PermissionError("Unsafe Python name: " + n.id)
        if isinstance(n, ast.Attribute) and (
            n.attr.startswith("_") or n.attr in (FORBIDDEN - {"compile", "replace"})
        ):
            raise PermissionError("Unsafe Python attribute: " + n.attr)
    compiled = compile(tree, "<directory-scoped-python>", "exec")
    os.chdir(workspace)
    read_roots = [
        workspace,
        pathlib.Path(sys.base_prefix).resolve(),
        pathlib.Path(sys.prefix).resolve(),
    ]

    def inside(p, roots):
        q = pathlib.Path(p).resolve()
        return any(q.is_relative_to(r) for r in roots)

    def audit(event, args):
        if event == "open":
            path, mode, flags = args
            if isinstance(path, int):
                if path not in [0, 1, 2]:
                    raise PermissionError("External file descriptor access denied")
                return
            writing = bool(
                flags
                & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            )
            if not inside(path, [workspace] if writing else read_roots):
                raise PermissionError("File access outside the task directory denied")
        elif event in {
            "os.remove",
            "os.rmdir",
            "os.rename",
            "os.replace",
            "os.link",
            "os.symlink",
            "os.system",
            "subprocess.Popen",
            "ctypes.dlopen",
            "socket.__new__",
        }:
            raise PermissionError(
                "Deletion, process or network operation denied: " + event
            )
        elif event in {"os.mkdir", "os.chdir", "os.listdir", "os.scandir"}:
            if args and args[0] is not None and not inside(args[0], [workspace]):
                raise PermissionError(
                    "Directory operation outside task directory denied"
                )
        elif event.startswith(("os.exec", "os.spawn")):
            raise PermissionError("Child process execution denied")

    sys.addaudithook(audit)
    original_import = builtins.__import__

    def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level or name not in ALLOWED:
            raise PermissionError("Import denied")
        return original_import(name, globals, locals, fromlist, level)

    names = [
        "print",
        "open",
        "len",
        "str",
        "int",
        "float",
        "bool",
        "bytes",
        "bytearray",
        "range",
        "enumerate",
        "zip",
        "sum",
        "min",
        "max",
        "sorted",
        "list",
        "dict",
        "set",
        "tuple",
        "abs",
        "round",
        "isinstance",
        "Exception",
        "ValueError",
        "TypeError",
        "RuntimeError",
        "AssertionError",
        "ord",
        "chr",
        "any",
        "all",
        "map",
        "filter",
        "repr",
        "format",
        "reversed",
        "next",
        "iter",
        "object",
    ]
    safe = {n: getattr(builtins, n) for n in names}
    safe["__import__"] = safe_import
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exec(compiled, {"__builtins__": safe, "__name__": "__main__"})
    text = output.getvalue()
    if len(text.encode("utf-8")) > 1048576:
        raise ValueError(
            "Tool output exceeds 1 MiB; save the result in a task file instead. No successful truncated result returned."
        )
    return {"ok": True, "stdout": text}


def run_python(workspace, code, timeout_seconds=30):
    try:
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                str(pathlib.Path(__file__).resolve()),
                "execute",
                str(pathlib.Path(workspace).resolve()),
            ],
            input=json.dumps({"code": code}, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=min(max(timeout_seconds, 1), 60),
            creationflags=0x08000000 if os.name == "nt" else 0,
            env={
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONIOENCODING": "utf-8",
            },
        )
        return (
            json.loads(p.stdout)
            if p.stdout.strip()
            else {"ok": False, "error": "Python executor failed: " + p.stderr[-1000:]}
        )
    except Exception as e:
        return {"ok": False, "error": str(e)}


def mcp(workspace):
    for line in sys.stdin:
        r = {}
        try:
            r = json.loads(line)
            id = r.get("id")
            method = r.get("method")
            params = r.get("params", {})
            if id is None:
                continue
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "scoped-python", "version": "0.1.0"},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {
                    "tools": [
                        {
                            "name": "run_python",
                            "description": "Execute a multiline Python standard-library script inside this task directory. Use pathlib/csv/decimal/hashlib. File deletion, external file access, networking and subprocesses are denied. Print a short result; save large results to files.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "code": {"type": "string"},
                                    "timeout_seconds": {
                                        "type": "integer",
                                        "minimum": 1,
                                        "maximum": 60,
                                    },
                                },
                                "required": ["code"],
                                "additionalProperties": False,
                            },
                        }
                    ]
                }
            elif method == "tools/call":
                if params.get("name") != "run_python":
                    raise ValueError("Unknown tool")
                outcome = run_python(workspace, **params.get("arguments", {}))
                result = {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(outcome, ensure_ascii=False),
                        }
                    ],
                    "isError": not outcome["ok"],
                }
            else:
                raise ValueError("Unknown method")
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
                        "id": (r.get("id") if isinstance(r, dict) else None),
                        "error": {"code": -32603, "message": str(e)},
                    }
                ),
                flush=True,
            )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["mcp", "execute"])
    p.add_argument("workspace")
    a = p.parse_args()
    if a.mode == "mcp":
        mcp(a.workspace)
    else:
        try:
            result = guarded(a.workspace, json.load(sys.stdin)["code"])
        except Exception as e:
            result = {"ok": False, "error": str(e)}
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    main()
