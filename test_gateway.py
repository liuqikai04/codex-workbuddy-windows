import importlib.util, json, pathlib, sys, time, unittest, uuid

ROOT = pathlib.Path(__file__).resolve().parent


class GatewayTests(unittest.TestCase):
    def setup_gateway(self):
        p = ROOT / "gateway.py"
        self.assertTrue(
            p.is_file(), "Windows persistent gateway has not been implemented"
        )
        spec = importlib.util.spec_from_file_location("gateway", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        case = ROOT / "test-evidence" / str(uuid.uuid4())
        case.mkdir(parents=True)
        cfg = {
            "state_dir": str(case / "state"),
            "allowed_roots": [str(case)],
            "command": [sys.executable, "-B", str(ROOT / "fixture_cli.py")],
            "profile_dir": str(case / "profile"),
            "backend_kind": "TEST_FIXTURE",
            "max_turns": 8,
        }
        cp = case / "config.json"
        cp.write_text(json.dumps(cfg), encoding="utf-8")
        g = m.Gateway(cp)
        req = case / "requirements.md"
        req.write_text("CREATE_PROOF", encoding="utf-8")
        return m, g, case, req

    def wait(self, g, id):
        for _ in range(100):
            t = g.status(id)
            if t["state"] not in ["queued", "running"]:
                return t
            time.sleep(0.1)
        self.fail("worker did not settle")

    def test_durable_completion_and_content_change_gate(self):
        m, g, c, r = self.setup_gateway()
        t = g.submit(str(r), str(c), ["proof.txt"], "key-one")
        done = self.wait(g, t["task_id"])
        self.assertEqual(done["state"], "needs_review")
        self.assertEqual(
            m.Gateway(g.config_file).status(t["task_id"])["state"], "needs_review"
        )
        (c / "proof.txt").write_text("tampered", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            g.accept(t["task_id"], "checked", ["independent check"])

    def test_idempotency_conflict_and_overlap(self):
        m, g, c, r = self.setup_gateway()
        t = g.submit(str(r), str(c), ["proof.txt"], "same")
        self.assertEqual(
            g.submit(str(r), str(c), ["proof.txt"], "same")["task_id"], t["task_id"]
        )
        r.write_text("CHANGED", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Idempotency"):
            g.submit(str(r), str(c), ["proof.txt"], "same")
        self.wait(g, t["task_id"])

    def test_same_session_rework_and_accept(self):
        m, g, c, r = self.setup_gateway()
        t = g.submit(str(r), str(c), ["proof.txt"], "first")
        a = self.wait(g, t["task_id"])
        self.assertEqual(a["state"], "needs_review")
        fb = c / "feedback.md"
        fb.write_text("CHANGE_PROOF", encoding="utf-8")
        b = g.rework(t["task_id"], str(fb))
        done = self.wait(g, t["task_id"])
        self.assertEqual(done["session_id"], a["session_id"])
        self.assertEqual(done["round"], 2)
        self.assertEqual((c / "proof.txt").read_text(), "round-two")
        self.assertEqual(
            g.accept(t["task_id"], "inspected", ["proof.txt equals round-two"])[
                "state"
            ],
            "accepted",
        )

    def test_exit_zero_auth_is_blocked(self):
        m, g, c, r = self.setup_gateway()
        r.write_text("MOCK_AUTH", encoding="utf-8")
        t = g.submit(str(r), str(c), ["proof.txt"], "auth")
        done = self.wait(g, t["task_id"])
        self.assertEqual(done["state"], "blocked")
        self.assertIn("AUTH_REQUIRED", done["error"])

    def test_missing_structured_result_is_not_success(self):
        m, g, c, r = self.setup_gateway()
        r.write_text("MOCK_EMPTY", encoding="utf-8")
        t = g.submit(str(r), str(c), ["proof.txt"], "empty")
        done = self.wait(g, t["task_id"])
        self.assertEqual(done["state"], "failed")

    def test_queued_cancel_does_not_launch_or_stall(self):
        m, g, c, r = self.setup_gateway()
        g.launch = lambda t: None
        t = g.submit(str(r), str(c), ["proof.txt"], "cancel-queued")
        self.assertEqual(g.cancel(t["task_id"])["state"], "cancelled")

    def test_overlapping_workspace_is_rejected(self):
        m, g, c, r = self.setup_gateway()
        g.launch = lambda t: None
        g.submit(str(r), str(c), ["proof.txt"], "one")
        with self.assertRaisesRegex(ValueError, "active task"):
            g.submit(str(r), str(c), ["proof.txt"], "two")

    def test_lost_worker_is_uncertain_not_replayed(self):
        m, g, c, r = self.setup_gateway()
        g.launch = lambda t: None
        t = g.submit(str(r), str(c), ["proof.txt"], "lost")
        g.change(
            t["task_id"], lambda t: t.update(state="running", worker_pid=2147483647)
        )
        self.assertEqual(g.status(t["task_id"])["state"], "uncertain")

    def test_completed_cli_session_is_preserved_when_artifact_missing(self):
        m, g, c, r = self.setup_gateway()
        r.write_text("MOCK_MISSING", encoding="utf-8")
        t = g.submit(str(r), str(c), ["proof.txt"], "missing")
        done = self.wait(g, t["task_id"])
        self.assertEqual(done["state"], "failed")
        self.assertTrue(done["session_verified"])

    def test_requirement_outside_authorized_roots_is_rejected(self):
        m, g, c, r = self.setup_gateway()
        outside = c.parent / (str(uuid.uuid4()) + ".txt")
        outside.write_text("private fixture", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Input escapes"):
            g.submit(str(outside), str(c), ["proof.txt"], "external-input")

    def test_output_path_escape_rejected(self):
        m, g, c, r = self.setup_gateway()
        with self.assertRaisesRegex(ValueError, "escapes"):
            g.submit(str(r), str(c), ["../outside.txt"], "escape")


if __name__ == "__main__":
    unittest.main(verbosity=2)
