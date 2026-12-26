$TaskName = "FeishuGiftBot"
$WsPidFile = "C:\Users\86183\.config\feishu-gift-bot\ws.pid"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Write-Host "Stopped Scheduled Task '$TaskName'."
}

if (Test-Path $WsPidFile) {
    $wsPid = (Get-Content $WsPidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
    if ($wsPid -match '^\d+$') {
        Stop-Process -Id ([int]$wsPid) -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped Feishu WS process (PID=$wsPid)."
    }
    Remove-Item $WsPidFile -Force -ErrorAction SilentlyContinue
}
