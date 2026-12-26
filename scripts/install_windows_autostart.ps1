$ErrorActionPreference = 'Stop'
$TaskName = "FeishuGiftBot"
$PythonW = "C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\pythonw.exe"
$BotScript = "D:\feishu\scripts\feishu_bot.py"
$LegacyPidFile = "C:\Users\86183\.config\feishu-gift-bot\bot.pid"

if (-not (Test-Path $PythonW)) {
    throw "pythonw.exe not found: $PythonW"
}
if (-not (Test-Path $BotScript)) {
    throw "Bot script not found: $BotScript"
}

# Stop legacy single-mode bot process if present before starting split ws/worker services
if (Test-Path $LegacyPidFile) {
    $oldPid = (Get-Content $LegacyPidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
    if ($oldPid -match '^\d+$') {
        Stop-Process -Id ([int]$oldPid) -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
    }
    Remove-Item $LegacyPidFile -Force -ErrorAction SilentlyContinue
}

$Action = New-ScheduledTaskAction -Execute $PythonW -Argument "`"$BotScript`" --mode ws --replace" -WorkingDirectory "D:\feishu"
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew

try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Description "Keep Feishu official WS long connection running at logon with auto-restart." `
        -Force | Out-Null
} catch {
    # Fallback without -User if restricted
    $TriggerFallback = New-ScheduledTaskTrigger -AtLogOn
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $TriggerFallback `
        -Settings $Settings `
        -Description "Keep Feishu official WS long connection running at logon with auto-restart." `
        -Force | Out-Null
}

Start-ScheduledTask -TaskName $TaskName
Write-Host "Registered and started Windows Scheduled Task '$TaskName' (--mode ws, crash auto-restart enabled)."
