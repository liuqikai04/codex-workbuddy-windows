"""Configure a dedicated local profile. Never modifies the user's Codex settings."""

import uuid, argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.json"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["init", "login", "check"])
    p.add_argument(
        "--model", help="Exact CodeBuddy CLI model ID; omit for the CLI default"
    )
    p.add_argument("--effort", choices=["low", "medium", "high"], default="low")
    args = p.parse_args()
    if args.action == "init":
        node = shutil.which("node")
        cli = (
            ROOT
            / "runtime"
            / "node_modules"
            / "@tencent-ai"
            / "codebuddy-code"
            / "bin"
            / "codebuddy"
        )
        if not node or not cli.is_file():
            p.error("Install Node.js and the local CodeBuddy package per README first")
        base = Path(os.environ["LOCALAPPDATA"]) / "CodexWorkBuddy" / uuid.uuid4().hex
        cfg = {
            "command": [node, str(cli)],
            "state_dir": str(base / "state"),
            "profile_dir": str(base / "profile"),
            "allowed_roots": [str(ROOT / "workspaces")],
            "max_turns": 20,
            "effort": args.effort,
            "model": args.model,
        }
        if CONFIG.exists():
            p.error(
                "Existing config.json preserved. Edit it locally to change settings."
            )
        for folder in [cfg["profile_dir"], cfg["state_dir"], *cfg["allowed_roots"]]:
            Path(folder).mkdir(parents=True, exist_ok=True)
        with CONFIG.open("x", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        print("Local paths saved to config.json. Next: python -B setup_bridge.py login")
        return
    if not CONFIG.is_file():
        p.error("Run init first")
    from gateway import Gateway

    g = Gateway(CONFIG)
    if args.action == "login":
        return subprocess.call(
            g.cfg["command"], cwd=g.cfg["allowed_roots"][0], env=g.environment()
        )
    if not all(Path(v).is_file() for v in g.cfg["command"]):
        p.error("Missing CLI or Node.js")
    for w in g.cfg["allowed_roots"]:
        g.workspace(w)
    return subprocess.call(g.cfg["command"] + ["--version"], env=g.environment())


if __name__ == "__main__":
    sys.exit(main())
