#Requires -Version 7.2
$ErrorActionPreference='Stop'
$adapter=Join-Path $PSScriptRoot WorkBuddy.ps1
& $adapter -CheckOnly
& $adapter -Action Draft -Message 'Read 任务.md' -X 1 -Y 2 -WindowKey sample -CheckOnly
foreach ($params in @(
    @{Action='Send';WindowKey='sample';X=1;Y=2},
    @{Action='Draft';Message="two$([char]10)lines";WindowKey='sample';X=1;Y=2},
    @{Action='Draft';Message='Missing coordinates'}
)) {
    $rejected=$false
    try { & $adapter @params -CheckOnly } catch { $rejected=$true }
    if (-not $rejected) { throw 'An invalid request was accepted.' }
}
'All offline adapter checks passed.'
