# WorkBuddy Desktop · 桌面模式

[English (Default)](../README.md) · [简体中文](../README.zh-CN.md)

## English

This optional PowerShell 7.2+ adapter reproduces the Windows window-message approach used with WorkBuddy 5.13.1. The original workflow used a human-selected group and model. This packaged adapter has offline checks only. It does not expose a background API or register a second MCP server.

1. Open WorkBuddy, choose the group, verify the directory and model settings manually. Save the requirement in that directory. Only include data the provider may receive.
2. Preview the client area with the first block below. Inspect the local image and measure a pixel inside the **empty** composer from the image's top left. Keep the image private. Never continue from a blank or stale preview.
3. Draft a short pointer to the file. Use the new preview to verify the exact text, group and model, then measure the **send** button again. If anything changes, stop and preview again.
4. Send once only if authorized. Check the task appears in the group. Wait for the actual files and review them. For corrections, repeat in that conversation with a feedback file. Never retry an uncertain send blindly.

## 简体中文

这个可选的 PowerShell 7.2+ 工具复用了 WorkBuddy 5.13.1 实验中的窗口消息方式。原流程由用户选定分组和模型。打包后的适配器仅做过离线检查，不提供后台 API，也不额外注册 MCP。

1. 打开 WorkBuddy，手动核对分组、目录、模型、思考强度和上下文。把允许交给服务商的需求文件放到该目录。
2. 运行第一段命令获取客户区截图。以截图左上角为原点，测量**空白输入框**内的像素坐标。截图可能含私人内容，请妥善保管。黑屏、过期或内容不符时停止。
3. 写入一行指向需求文件的简短消息。重新截图，逐字核对内容、分组和模型，再量取**发送按钮**的坐标。布局变化时重新预览。
4. 确认授权后只发一次。在分组内核实任务出现，等文件实际生成后逐项审核。返工时在原会话用反馈文件重复操作。无法确认是否发送成功时不要重发。

## Commands · 命令

Run from the repository root. Use a private PNG path for each preview. / 在仓库根目录运行，每次预览使用新的私有 PNG 路径。

```powershell
$adapter = '.\desktop\WorkBuddy.ps1'
function Get-PrivateBuddyPreview {
    $png = Join-Path $env:LOCALAPPDATA ("buddy-" + [guid]::NewGuid() + ".png")
    & $adapter -Action Preview -Snapshot $png
}
$before = Get-PrivateBuddyPreview
$before
```

After inspecting the image / 检查截图后执行

```powershell
$draftX = [int](Read-Host 'Input X')
$draftY = [int](Read-Host 'Input Y')
& $adapter -Action Draft -WindowKey $before.WindowKey -X $draftX -Y $draftY -Message 'Read requirements.md in this group and create the requested outputs here.'
$draft = Get-PrivateBuddyPreview
$draft
```

Only after reviewing the draft / 仅在确认草稿无误后执行

```powershell
$sendX = [int](Read-Host 'Send X')
$sendY = [int](Read-Host 'Send Y')
& $adapter -Action Send -WindowKey $draft.WindowKey -X $sendX -Y $sendY -ConfirmSend
Start-Sleep -Seconds 2
Get-PrivateBuddyPreview
```

**Limits / 限制** — Window identity and size are checked. A coordinate cannot prove which control it targets. A draft click at the wrong position can trigger another operation. No clipboard, global keystrokes or saved coordinates are used. Messages must be single-line BMP text. Keep emoji and long instructions in the file. A posted event provides no proof of execution.

工具检查窗口标识和大小，无法确认坐标对应哪个控件。草稿坐标错误也可能触发其他操作。不使用剪贴板、全局按键或预存坐标。消息限单行基本多文种平面字符，表情和长需求放在文件中。窗口消息投递成功后仍需检查实际任务状态。
