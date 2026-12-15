# Codex WorkBuddy Windows

[English (Default)](README.md) · [简体中文](README.zh-CN.md)

![Windows](https://img.shields.io/badge/Windows-11-0078D4) ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) [![License](https://img.shields.io/badge/License-Apache--2.0-287449)](LICENSE)

[Quick start](#quick-start) · [Desktop guide](desktop/README.md) · [Contributing](CONTRIBUTING.md) · [Credits](REFERENCES.md)

Give Codex a goal. Codex writes a brief, delegates the work to Tencent CodeBuddy CLI and checks the files. When a check fails, Codex can send targeted feedback to the same verified session. Short status messages keep full worker logs out of the conversation.

```text
Codex → UTF-8 brief → MCP → CodeBuddy CLI → files → Codex review
                              ↑                         │
                              └──── feedback ───────────┘
```

| Route | Use it for | Limits |
|---|---|---|
| **Background CLI (default)** | File tasks, tabular data and local Python. No mouse or window control. | Separate CLI login. No guarantee of desktop groups, shared credits, connectors or model parity. |
| [WorkBuddy Desktop (experimental)](desktop/README.md) | Use an existing group and model through the Windows app. | Manual visual checks, explicit send. Sensitive to layout and app updates. |

Independent project. No Tencent or OpenAI affiliation. Real jobs may consume credits. Savings depend on the task and review work.

## Quick start

Use Windows 11, PowerShell 7.2+, Python 3.11+, a current Node.js LTS with npm, Codex with MCP support and your own [CodeBuddy CLI account](https://www.codebuddy.ai/docs/cli/quickstart). Python requires only the standard library.

### 1. Clone and verify offline

```powershell
git clone https://github.com/liuqikai04/codex-workbuddy-windows.git
Set-Location codex-workbuddy-windows
python -B -X utf8 -m unittest discover -v
pwsh -NoProfile -File .\desktop\Test-Adapter.ps1
```

Tests simulate the CLI and keep local fixtures in **test-evidence/**. They use no account, model or desktop window.

### 2. Install the worker and log in

```powershell
npm install --prefix ./runtime --no-save --no-package-lock @tencent-ai/codebuddy-code@2.180.0
python -B setup_bridge.py init
python -B setup_bridge.py check
python -B setup_bridge.py login
```

Finish the interactive CLI login, then exit the CLI. **check** verifies paths and version only. **init** creates a local config.json and workspaces/ directory. State and the login profile use a separate folder under %LOCALAPPDATA%\CodexWorkBuddy. Do not commit or share them. Set an exact CLI model ID with **init --model MODEL_ID --effort high** on first setup or edit config.json locally later. The default is the CLI’s model with low effort.

### 3. Register the stdio server

```powershell
$python = python -c "import sys; print(sys.executable)"
$bridge = (Resolve-Path .\gateway.py).Path
codex mcp add workbuddy_windows -- $python -B $bridge mcp
codex mcp get workbuddy_windows
```

If the CLI is unavailable, add the following to your [Codex MCP configuration](https://developers.openai.com/codex/mcp/) **instead**. Replace both example paths with the values above. Check for an existing entry before changing it. Restart your Codex session.

```toml
[mcp_servers.workbuddy_windows]
command = 'C:\Python311\python.exe'
args = ['-B', 'C:\Projects\codex-workbuddy-windows\gateway.py', 'mcp']
```

### 4. Delegate one small task

Open this repository in Codex and send the prompt below. A real run may use your CLI quota. For repeat use, review and merge the [project instructions](examples/AGENTS.md) into your chosen project.

> Use workbuddy_windows. Create a fresh folder in workspaces and copy examples/requirements.md into it. Submit that file with a new stable key and proof.txt as the artifact. Wait, read the bytes and verify UTF-8, LF and the final newline. Copy examples/feedback.md into the same folder and request one revision on the same task ID. Verify the revised bytes before accepting with evidence. Do not control desktop windows.

## Tool contract

| MCP | Inputs and behavior |
|---|---|
| workbuddy_submit | Absolute requirement_file and workspace under allowed_roots, relative artifacts, idempotency_key, optional timeout_seconds (5–7200). |
| workbuddy_status | Read task_id after disconnect. No resubmission. |
| workbuddy_wait | Wait on task_id for up to 55 seconds per call. |
| workbuddy_rework | Use task_id and a new feedback_file. Up to five revisions. |
| workbuddy_accept | Supply task_id, note and evidence (list of strings). Output hashes are checked again. |
| workbuddy_cancel | Request cancellation by task_id. Partial files remain. |

A successful CLI result with matching session ID and expected files moves to **needs_review**. Inspect actual content independently. For **uncertain**, inspect local state and the worker process before taking action. There is no automatic replay. A zero exit code alone cannot prove success. SHA-256 checks local bytes only. It cannot certify what a remote model read or understood.

## Trust and privacy

Use dedicated directories with shareable data only. The CLI sends prompts to its provider and can edit files. **acceptEdits** allows edits. Python import and audit checks reduce accidental access but provide no OS isolation. Run in a disposable account or VM for stronger isolation. Do not use with untrusted code or secrets. Full prompts, outputs and stderr persist locally. Summaries are limited to 1,500 characters. Keep test evidence, profiles, logs and desktop images private.

To disconnect, run `codex mcp remove workbuddy_windows`. Local files remain.

[Apache-2.0](LICENSE) · [NOTICE](NOTICE) · [Design references](REFERENCES.md)
