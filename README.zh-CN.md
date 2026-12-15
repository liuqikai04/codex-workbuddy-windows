# Codex WorkBuddy Windows

[English (Default)](README.md) · [简体中文](README.zh-CN.md)

![Windows](https://img.shields.io/badge/Windows-11-0078D4) ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) [![License](https://img.shields.io/badge/License-Apache--2.0-287449)](LICENSE)

[快速开始](#快速开始) · [桌面指南](desktop/README.md) · [参与贡献](CONTRIBUTING.md) · [参考来源](REFERENCES.md)

你给 Codex 一个目标。Codex 写需求、交给腾讯 CodeBuddy CLI 执行，再读取实际文件验收。发现问题时，Codex 可以把修改意见发回已核实的同一会话。执行日志留在本机，主对话只接收简报。

```text
Codex → UTF-8 brief → MCP → CodeBuddy CLI → files → Codex review
                              ↑                         │
                              └──── feedback ───────────┘
```

| 连接方式 | 适用场景 | 限制 |
|---|---|---|
| **后台 CLI（默认）** | 文件任务、表格数据和本地 Python，无需操作窗口和鼠标。 | CLI 单独登录。桌面分组同步、积分共用、连接器与模型等价性均未确认。 |
| [WorkBuddy 桌面端（实验性）](desktop/README.md) | 通过 Windows 客户端使用已选分组和模型。 | 需要目视核对和显式发送，受布局与版本影响。 |

独立社区项目，与腾讯及 OpenAI 无隶属关系。真实任务可能消耗积分，实际节省量取决于任务和审核成本。

## 快速开始

准备 Windows 11、PowerShell 7.2+、Python 3.11+、Node.js LTS 和 npm、支持 MCP 的 Codex 以及自己的 [CodeBuddy CLI 账号](https://www.codebuddy.ai/docs/cli/quickstart)。Python 部分仅用标准库。

### 1. 克隆并离线验证

```powershell
git clone https://github.com/liuqikai04/codex-workbuddy-windows.git
Set-Location codex-workbuddy-windows
python -B -X utf8 -m unittest discover -v
pwsh -NoProfile -File .\desktop\Test-Adapter.ps1
```

测试用本地模拟执行器，在 **test-evidence/** 保留复现材料。不会调用账号、模型或访问桌面窗口。

### 2. 安装执行器并登录

```powershell
npm install --prefix ./runtime --no-save --no-package-lock @tencent-ai/codebuddy-code@2.180.0
python -B setup_bridge.py init
python -B setup_bridge.py check
python -B setup_bridge.py login
```

按 CLI 提示完成登录后退出。**check** 只检查路径和版本。**init** 会生成本地 config.json 和 workspaces/，状态和登录资料保存在 %LOCALAPPDATA%\CodexWorkBuddy 下的独立目录。请勿提交或分享。首次初始化可用 **init --model MODEL_ID --effort high** 指定 CLI 支持的模型 ID 和思考强度，以后可编辑本地 config.json。默认沿用 CLI 模型，思考强度为低。

### 3. 注册标准输入输出 MCP 服务

```powershell
$python = python -c "import sys; print(sys.executable)"
$bridge = (Resolve-Path .\gateway.py).Path
codex mcp add workbuddy_windows -- $python -B $bridge mcp
codex mcp get workbuddy_windows
```

如果没有可用的 Codex 命令，可改用下面的 [Codex MCP 配置](https://developers.openai.com/codex/mcp/)，将两个示例路径替换为上面得到的实际路径。先检查已有配置，避免重复注册或覆盖。重新打开 Codex 会话。

```toml
[mcp_servers.workbuddy_windows]
command = 'C:\Python311\python.exe'
args = ['-B', 'C:\Projects\codex-workbuddy-windows\gateway.py', 'mcp']
```

### 4. 用一个小任务试跑

在 Codex 打开本仓库，发送下面这段话。真实执行可能消耗 CLI 额度。长期使用可以先审阅[协作规则示例](examples/AGENTS.md)，再合并进自己的项目约定。

> 使用 workbuddy_windows。在 workspaces 下新建独立目录，把 examples/requirements.md 复制进去。以新的固定幂等键提交，预期产物为 proof.txt。等待完成，检查 UTF-8、LF 和末尾换行。再把 examples/feedback.md 复制进去，沿用同一任务编号返工一次。按字节核对修改结果后附证据验收。不要操作桌面窗口。

## 工具约定

| MCP | 参数与行为 |
|---|---|
| workbuddy_submit | 授权目录下的绝对路径 requirement_file 和 workspace、相对产物路径数组 artifacts、幂等键 idempotency_key，以及可选超时 timeout_seconds（5–7200 秒）。 |
| workbuddy_status | 断线后用原 task_id 查询，不重复提交。 |
| workbuddy_wait | 每次按 task_id 等待最多 55 秒。 |
| workbuddy_rework | 传入 task_id 和新反馈文件 feedback_file，最多返工五次。 |
| workbuddy_accept | 传入 task_id、note 和字符串数组 evidence，再次核对成果哈希。 |
| workbuddy_cancel | 按 task_id 请求取消，可能留下已写入的文件。 |

CLI 成功、会话编号匹配且产物存在后进入 **needs_review**，仍需独立检查内容。遇到 **uncertain** 时先核对本机记录和进程，不自动重发。仅退出码为零无法证明成功。SHA-256 用于核对本地字节，不能证明远端模型完整读取或理解了内容。

## 权限与隐私

仅在专用目录中放置允许分享的材料。CLI 会向服务商发送提示词，并通过 **acceptEdits** 模式修改文件。Python 导入限制和审计检查只能降低误用风险，无法提供操作系统级隔离。需要更强隔离时使用专用账户或虚拟机。不要处理不可信代码或凭据。完整提示词、输出及错误日志会保存在本机，简报上限 1,500 字符。测试证据、登录资料、日志和窗口截图均应保密。

如需断开连接，执行 `codex mcp remove workbuddy_windows`，本机文件会保留。

[Apache-2.0](LICENSE) · [NOTICE](NOTICE) · [设计参考](REFERENCES.md)
