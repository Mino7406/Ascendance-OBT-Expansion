. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "Stop fake server"
$sp = Get-StubPid
if ($sp) {
    Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue
    Write-Ok ("Stopped PID " + $sp)
} else {
    Write-Info "The server was already off"
}

$hostsOk = Stop-HostsSession

if (Test-GameRunning) {
    Write-Warn2 "The game is still running. With the server off it will get connection errors. Quit the game from its menu too."
}

if (-not $hostsOk) { exit 1 }
