# Local subprocess fixture: never connects to WorkBuddy or any model.
import json, pathlib, sys, hashlib

args = sys.argv[1:]
session = (
    args[args.index("--resume") + 1]
    if "--resume" in args
    else args[args.index("--session-id") + 1]
)
prompt = sys.stdin.buffer.read().decode("utf-8")
pathlib.Path("observed.sha").write_text(hashlib.sha256(prompt.encode()).hexdigest())
if "MOCK_AUTH" in prompt:
    print("Authentication required. Please use /login command")
    sys.exit(0)
if "MOCK_EMPTY" in prompt:
    sys.exit(0)
if "MOCK_MISSING" not in prompt:
    pathlib.Path("proof.txt").write_text(
        "round-two" if "CHANGE_PROOF" in prompt else "round-one", encoding="utf-8"
    )
print(
    json.dumps(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "session_id": session,
            "result": "local subprocess fixture",
        }
    )
)
