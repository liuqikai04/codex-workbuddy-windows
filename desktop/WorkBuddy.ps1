# SPDX-License-Identifier: Apache-2.0
#Requires -Version 7.2
[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('Preview','Draft','Send')]
    [string]$Action = 'Preview',
    [string]$Snapshot,
    [string]$WindowKey,
    [int]$X = -1,
    [int]$Y = -1,
    [string]$Message,
    [switch]$ConfirmSend,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw 'Windows only' }
if ($Action -eq 'Send' -and -not $ConfirmSend) { throw 'Review the draft first. Send requires -ConfirmSend.' }
if ($Action -eq 'Draft' -and ($Message -notmatch '\S' -or $Message.Length -gt 1024 -or $Message -match '[\p{Cc}\p{Cs}\p{Zl}\p{Zp}]')) {
    throw 'Use one short line of BMP text, without controls or emoji. Put complete UTF-8 requirements in a file.'
}
if ($Action -ne 'Preview' -and ($X -lt 0 -or $Y -lt 0 -or -not $WindowKey)) {
    throw 'Supply the window key and client coordinates from Preview.'
}
Add-Type -AssemblyName System.Drawing
if (-not ('BuddyClient' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class BuddyClient {
    [StructLayout(LayoutKind.Sequential)] public struct Rect { public int left, top, right, bottom; }
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hwnd, out Rect rect);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
    [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    public static extern bool PostMessage(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam);
}
'@
}
if ($CheckOnly) { return 'Interop loaded. No desktop interaction.' }

function Get-BuddyWindow {
    $apps = @(Get-Process -Name WorkBuddy-app -ErrorAction SilentlyContinue | Where-Object {
        $_.MainWindowHandle -and $_.MainWindowTitle -eq 'WorkBuddy'
    })
    if ($apps.Count -ne 1) { throw 'Expected one WorkBuddy main window.' }
    $handle = $apps[0].MainWindowHandle
    if ([BuddyClient]::IsIconic($handle)) { throw 'Restore WorkBuddy and preview again.' }
    $rect = New-Object BuddyClient+Rect
    if (-not [BuddyClient]::GetClientRect($handle, [ref]$rect)) { throw 'Cannot measure window.' }
    $key = '{0}-{1}-{2}x{3}' -f $apps[0].Id, $handle, $rect.right, $rect.bottom
    [pscustomobject]@{ Handle=$handle; Width=$rect.right; Height=$rect.bottom; Key=$key }
}

function Send-BuddyEvent([uint32]$Code, [int]$Value, [int]$Point) {
    if (-not [BuddyClient]::PostMessage($win.Handle, $Code, $Value, $Point)) {
        throw 'Delivery interrupted. Inspect the window before retrying.'
    }
}

$oldDpi = [BuddyClient]::SetThreadDpiAwarenessContext(-4)
try {
    $win = Get-BuddyWindow
    if ($Action -eq 'Preview') {
        if (-not $Snapshot) { throw 'Choose a new private PNG path with -Snapshot.' }
        $dest = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Snapshot)
        if ([IO.Path]::GetExtension($dest) -ne '.png') { throw 'Use a .png file.' }
        if (-not $PSCmdlet.ShouldProcess($dest,'Save WorkBuddy window image')) { return }
        $bitmap = [Drawing.Bitmap]::new($win.Width,$win.Height)
        try {
            $g = [Drawing.Graphics]::FromImage($bitmap)
            $dc = $g.GetHdc()
            try {
                if (-not [BuddyClient]::PrintWindow($win.Handle,$dc,3)) { throw 'Preview failed.' }
            } finally { $g.ReleaseHdc($dc); $g.Dispose() }
            $stream = [IO.File]::Open($dest,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
            try { $bitmap.Save($stream,[Drawing.Imaging.ImageFormat]::Png) }
            finally { $stream.Dispose() }
        } finally { $bitmap.Dispose() }
        return [pscustomobject]@{ WindowKey=$win.Key; Image=$dest }
    }
    if ($win.Key -cne $WindowKey -or $X -ge $win.Width -or $Y -ge $win.Height) {
        throw 'Window changed or point outside client. Preview again.'
    }
    if (-not $PSCmdlet.ShouldProcess($WindowKey,"$Action at ($X,$Y)")) { return }
    $point = $X + 65536 * $Y
    Send-BuddyEvent 512 0 $point
    Start-Sleep -Milliseconds 100
    Send-BuddyEvent 513 1 $point
    Send-BuddyEvent 514 0 $point
    if ($Action -eq 'Draft') {
        Start-Sleep -Milliseconds 300
        if ((Get-BuddyWindow).Key -cne $WindowKey) { throw 'Window changed.' }
        foreach ($ch in $Message.ToCharArray()) {
            Send-BuddyEvent 258 ([int]$ch) 1
            Start-Sleep -Milliseconds 5
        }
    }
    "Posted $Action. Preview again to verify actual state."
} finally {
    if ($oldDpi) { [void][BuddyClient]::SetThreadDpiAwarenessContext($oldDpi) }
}
