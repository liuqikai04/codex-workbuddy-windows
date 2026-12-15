# Contributing · 参与贡献

Please reproduce problems with synthetic files. Include the OS, Python and CLI versions, expected result, observed task state and a small regression test. Do not post real prompts, local paths, screenshots, login profiles, raw logs or tokens. Describe any change to permissions, account access or network activity explicitly.

请使用合成数据复现问题，说明系统、Python 与 CLI 版本、预期结果、实际任务状态并添加回归测试。禁止上传真实需求、本机路径、截图、登录目录、原始日志或令牌。涉及权限、账号访问或联网的改动请单独说明。

```powershell
python -B -X utf8 -m unittest discover -v
pwsh -NoProfile -File .\desktop\Test-Adapter.ps1
git diff --check
```

The first two commands run offline. The example worker is a fixture. UI checks stop before any window lookup. Inspect staged files before publishing.
前两条命令离线运行，使用模拟执行器，桌面检查在访问窗口前停止。发布前逐项核对暂存区。

Contributions are offered under [Apache-2.0](LICENSE). / 贡献按 [Apache-2.0](LICENSE) 授权。
