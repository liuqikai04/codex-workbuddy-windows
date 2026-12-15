import json, subprocess, sys, unittest
from test_gateway import GatewayTests as _tests
from gateway import ROOT
from pathlib import Path


class ProtocolTests(unittest.TestCase):
    setup_gateway = _tests.setup_gateway
    wait = _tests.wait

    def test_stdio_and_large_utf8(self):
        m, g, c, r = self.setup_gateway()
        body = "你好🧵\r\ne\u0301\n".encode() * 24000
        r.write_bytes(body)
        args = {
            "requirement_file": str(r),
            "workspace": str(c),
            "artifacts": ["proof.txt"],
            "idempotency_key": "repeat",
        }
        messages = [
            {"id": 1, "method": "initialize"},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {
                "id": 3,
                "method": "tools/call",
                "params": {"name": "workbuddy_submit", "arguments": args},
            },
        ]
        raw = "".join(
            json.dumps(dict(msg, jsonrpc="2.0"), ensure_ascii=False) + "\n"
            for msg in messages
        )
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "gateway.py"),
                "--config",
                str(g.config_file),
                "mcp",
            ],
            input=raw,
            text=True,
            encoding="utf8",
            capture_output=True,
            check=True,
            timeout=20,
        )
        replies = [json.loads(s)["result"] for s in p.stdout.splitlines()]
        self.assertEqual(len(replies[1]["tools"]), 6)
        t = json.loads(replies[2]["content"][0]["text"])
        done = self.wait(g, t["task_id"])
        self.assertEqual(done["state"], "needs_review", done)
        self.assertIn(body, Path(done["logs"], "stdin.utf8").read_bytes())
        self.assertEqual(
            Path(c, "observed.sha").read_text(),
            m.sha(Path(done["logs"], "stdin.utf8").read_bytes()),
        )

    def test_no_nested_writers_or_replay(self):
        m, g, c, r = self.setup_gateway()
        sub = c / "nested"
        sub.mkdir()
        g.launch = lambda t: None
        first = g.submit(str(r), str(c), ["proof.txt"], "one")
        g.change(first["task_id"], lambda t: t.update(state="uncertain"))
        with self.assertRaisesRegex(ValueError, "active task"):
            g.submit(str(r), str(sub), ["proof.txt"], "two")

    def test_ignored_secrets(self):
        import os
        from unittest.mock import patch

        m, g, c, r = self.setup_gateway()
        with patch.dict(os.environ, {"GH_TOKEN": "dummy", "OPENAI_API_KEY": "dummy"}):
            self.assertNotIn("GH_TOKEN", g.environment())
            self.assertNotIn("OPENAI_API_KEY", g.environment())


del _tests
