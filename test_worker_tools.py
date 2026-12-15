import importlib.util, pathlib, unittest, uuid

ROOT = pathlib.Path(__file__).resolve().parent


class ScopedPythonTests(unittest.TestCase):
    def tool(self):
        p = ROOT / "worker_tools.py"
        self.assertTrue(p.exists(), "Scoped Python tool not implemented")
        s = importlib.util.spec_from_file_location("worker_tools", p)
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        w = ROOT / "test-evidence" / str(uuid.uuid4())
        w.mkdir(parents=True)
        return m, w

    def test_multiline_unicode_and_bytes_work(self):
        m, w = self.tool()
        r = m.run_python(
            w,
            "from pathlib import Path\nfrom decimal import Decimal\nPath('x.txt').write_bytes('中文🧵\\r\\n'.encode('utf-8'))\nprint(int(Decimal('12.37')*100))",
        )
        self.assertTrue(r["ok"], r)
        self.assertEqual((w / "x.txt").read_bytes(), "中文🧵\r\n".encode())
        self.assertIn("1237", r["stdout"])

    def test_deletion_is_rejected(self):
        m, w = self.tool()
        (w / "keep.txt").write_text("keep")
        r = m.run_python(w, "from pathlib import Path\nPath('keep.txt').unlink()")
        self.assertFalse(r["ok"])
        self.assertTrue((w / "keep.txt").exists())

    def test_outside_file_access_is_rejected(self):
        m, w = self.tool()
        outside = w.parent / (str(uuid.uuid4()) + ".txt")
        outside.write_text("PRIVATE FIXTURE")
        r = m.run_python(
            w,
            "from pathlib import Path\nprint(Path("
            + repr(str(outside))
            + ").read_text())",
        )
        self.assertFalse(r["ok"])
        self.assertNotIn("PRIVATE FIXTURE", r.get("stdout", ""))

    def test_benign_regex_and_string_methods_are_allowed(self):
        m, w = self.tool()
        r = m.run_python(
            w,
            "import re\np = re.compile('a+')\nprint(p.fullmatch('aaa') is not None)\nprint('hello'.replace('h','H'))",
        )
        self.assertTrue(r["ok"], r)
        self.assertIn("Hello", r["stdout"])

    def test_file_replace_still_denied_by_audit_hook(self):
        m, w = self.tool()
        (w / "keep.txt").write_text("keep")
        r = m.run_python(
            w, "from pathlib import Path\nPath('keep.txt').replace('moved.txt')"
        )
        self.assertFalse(r["ok"])
        self.assertTrue((w / "keep.txt").exists())
        self.assertFalse((w / "moved.txt").exists())

    def test_network_and_subprocess_imports_rejected(self):
        m, w = self.tool()
        for code in [
            "import socket",
            "import subprocess",
            "import ctypes",
            "print(globals())",
        ]:
            self.assertFalse(m.run_python(w, code)["ok"], code)


if __name__ == "__main__":
    unittest.main(verbosity=2)
