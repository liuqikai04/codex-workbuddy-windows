# References · 参考来源

[English](README.md) · [简体中文](README.zh-CN.md)

The Windows implementation grew out of a comparison of these projects. We credit their ideas below. This distribution includes no source files, branding, screenshots, binaries, or license grants from these projects. Each link points to a separate project with its own terms.

本仓库从 Windows 实验代码整理而来。以下项目用于方案调研与设计参考。未打包这些项目的源码、商标图、截图、二进制文件或授权。各项目按各自条款使用。

| Project / 项目 | Design reference / 参考点 | License check / 许可检查 |
|---|---|---|
| [dudu555-djiao/codex-workbuddy-gateway](https://github.com/dudu555-djiao/codex-workbuddy-gateway) | Persistent tasks, review gates and same-session rework / 持久任务、独立验收与同会话返工 | No license identified by GitHub. No code reused. / GitHub 未识别许可，未复用源码 |
| [LinHaiJ/workbuddy-mcp](https://github.com/LinHaiJ/workbuddy-mcp) | CLI via MCP / 通过 MCP 调用命令行 | [MIT](https://github.com/LinHaiJ/workbuddy-mcp/blob/main/LICENSE) |
| [gosick233-cloud/Codex-WorkBuddy-Desktop-Bridge](https://github.com/gosick233-cloud/Codex-WorkBuddy-Desktop-Bridge) | Desktop integration comparison / 桌面接入方案对比 | [MIT](https://github.com/gosick233-cloud/Codex-WorkBuddy-Desktop-Bridge/blob/main/LICENSE) |
| [jie023/workbuddy-acp-bridge](https://github.com/jie023/workbuddy-acp-bridge) | ACP comparison / ACP 方案对比 | No license identified by GitHub. No code reused. / GitHub 未识别许可，未复用源码 |

## Interfaces · 接口资料

- [OpenAI Codex MCP](https://developers.openai.com/codex/mcp/)
- [Tencent CodeBuddy CLI installation](https://www.codebuddy.ai/docs/cli/installation) · [Tool loading](https://www.codebuddy.ai/docs/cli/tool-defer-overlay)
- [Tencent WorkBuddy desktop](https://www.codebuddy.ai/docs/zh/workbuddy/Quickstart)
- [Win32 PrintWindow](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-printwindow) · [PostMessageW](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-postmessagew)

Install external software separately under its own terms. The [Apache License 2.0](LICENSE) covers the original files in this repository.
外部软件请自行按对应条款安装。本仓库原创部分按 [Apache-2.0](LICENSE) 授权。
