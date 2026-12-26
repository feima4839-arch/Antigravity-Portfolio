param(
    [int]$Tail = 50,
    [switch]$Follow
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$LogFile = "C:\Users\86183\.config\feishu-gift-bot\bot.log"

if (-not (Test-Path $LogFile)) {
    Write-Host "Log file does not exist yet: $LogFile"
    exit 0
}

if ($Follow) {
    Get-Content -Path $LogFile -Encoding UTF8 -Tail $Tail -Wait
} else {
    Get-Content -Path $LogFile -Encoding UTF8 -Tail $Tail
}
