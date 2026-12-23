param([switch]$Quick)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

$stub  = if (Test-StubRunning) { "on (PID " + (Get-StubPid) + ")" } else { "off" }
$hosts = if (-not (Test-HostsConfigured)) { "off (only while playing)" }
         elseif (-not (Test-HostsValid)) { "broken (0.0.0.0) - clear with [3]" }
         elseif ((Get-HostsSessionPid) -or (Test-GameRunning)) { "on (cleared when the game closes)" }
         else { "left over - clear with [3]" }
$ca    = if (Test-CaInstalled) { "OK" } else { "not set" }
$gdir  = Get-GameDir

Write-Output ("STUB="  + $stub)
Write-Output ("HOSTS=" + $hosts)
Write-Output ("CA="    + $ca)
Write-Output ("MODE=" + $(switch (Get-LaunchPref) { "steam" { "Run via Steam" } "shortcut" { "Steam shortcut" } default { "Run exe directly (default)" } }))

if ($Quick) { return }

$game = Get-GameDir -Interactive
Write-Head "Detailed status"

Write-Info ("Core folder : " + $P.Core)
Write-Info ("Game folder : " + $(if ($game) { $game } else { "not found (run [1] again and drag in the folder)" }))
Write-Info ("Fake server : " + $stub)
Write-Info ("hosts      : " + $hosts)
Write-Info ("Certificate : " + $ca)
if (Test-GameRunning) { Write-Info "Game        : running" } else { Write-Info "Game        : off" }

Write-Head "Addresses in hosts"
$h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
if (Test-Path $h) {
    $lines = [System.IO.File]::ReadAllLines($h) | Where-Object { $_ -match "^127\.0\.0\.1\s+" }
    if ($lines) { $lines | ForEach-Object { Write-Host ("    " + $_.Trim()) } }
    else { Write-Info "(none)" }
}

Write-Head ("Server port " + (Get-StubAddress))
$c = Get-NetTCPConnection -LocalPort $STUB_PORT -State Listen -ErrorAction SilentlyContinue
if ($c) { $c | ForEach-Object { Write-Info ("in use " + $_.LocalAddress + ":" + $_.LocalPort + "  PID " + $_.OwningProcess) } }
else { Write-Info "unused (server off)" }

$other = Get-Loopback443Owner
if ($other) {
    Write-Info ("Note: 127.0.0.1:443 is used by " + $other + " (unrelated to this tool)")
}

Write-Head "Recent logs"
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($log) {
    Write-Info ($log.Name + "   " + [math]::Round($log.Length/1KB,1) + " KB   " + $log.LastWriteTime)
    Get-Content $log.FullName | Where-Object { $_ -notmatch 'STATS' } | Select-Object -Last 8 |
        ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
} else { Write-Info "(none)" }
