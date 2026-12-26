$ErrorActionPreference = 'Stop'
$TaskName = "FeishuGiftBot"
$PythonW = "C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\pythonw.exe"
$BotScript = "D:\feishu\scripts\feishu_bot.py"

if (-not (Test-Path $PythonW)) {
    throw "pythonw.exe not found: $PythonW"
}
if (-not (Test-Path $BotScript)) {
    throw "Bot script not found: $BotScript"
}

$Action = New-ScheduledTaskAction -Execute $PythonW -Argument "`"$BotScript`" --replace" -WorkingDirectory "D:\feishu"
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Keep Feishu official WS long connection running for Antigravity-Portfolio gift bot." `
    -Force | Out-Null

Write-Host "Registered Windows Scheduled Task '$TaskName' (runs at logon via pythonw.exe)."
