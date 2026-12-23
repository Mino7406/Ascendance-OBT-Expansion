param(
    [string]$GameDir,
    [switch]$NoLaunch
)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
Invoke-KitCleanup
$pyExe = Get-PythonExe
if (-not $pyExe) {
    Write-Err2 "No Python yet. The folder _runtime\python is missing: extract the whole ZIP again."
    return
}

Write-Head "Start fake server"

if (-not (Test-CaInstalled)) {
    Write-Warn2 "The certificate is not registered. The game will fail to connect. Run [1] Install first."
}

$mk = Join-Path $P.Certs "make_certs.py"
if (Test-Path $mk) {
    Write-Info "Checking certificates (recreated if missing or expired) ..."
    & $pyExe $mk 2>&1 | Select-Object -Last 3 | ForEach-Object {
        Write-Host ("    " + $_) -ForegroundColor DarkGray
    }
    $defCrt = Join-Path $P.Certs "leaf\_default.crt"
    if (-not (Test-Path $defCrt)) {
        Write-Warn2 "No default server certificate (some connections may fail)"
    }
}

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) {
    Write-Err2 "Game folder not found. Run [1] again and drag in the game folder."
}

$old = Get-StubPid
if ($old) {
    Write-Info ("Stopping the running server PID " + $old)
    Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

$stubPy = Join-Path $P.Stub "stub_server.py"
$logs   = $P.Logs
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$out = Join-Path $logs "server.out"
$err = Join-Path $logs "server.err"

$args = @(('"' + $stubPy + '"'), "--host", $STUB_HOST, "--port", $STUB_PORT)
Write-Info "Offline: using only the responses saved in routes.json"
Write-Info ("Listening on: " + (Get-StubAddress))

$proc = Start-Process -FilePath $pyExe -ArgumentList $args -WindowStyle Hidden `
        -WorkingDirectory $P.Stub -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
Start-Sleep -Seconds 3

if (Test-StubRunning) {
    Write-Ok ("Fake server running PID " + $proc.Id + "  address " + (Get-StubAddress))
} else {
    Write-Err2 "Could not start the fake server. Error log:"
    $owner = Get-StubPortOwner
    if ($owner) { Write-Err2 ("" + (Get-StubAddress) + " is in use by another program: " + $owner + " (close that program and try again)") }
    if (Test-Path $err) { Get-Content $err -Tail 10 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor Red } }
    return
}

Write-Info "Self check:"
$selftest = Join-Path $P.Core "selftest.py"
if (Test-Path $selftest) {
    $probeHost = $STUB_HOST
    if ($probeHost -eq "0.0.0.0" -or $probeHost -eq "::") { $probeHost = "127.0.0.1" }
    & $pyExe $selftest --host $probeHost --port $STUB_PORT 2>&1 | Select-Object -Last 6 | ForEach-Object {
        Write-Host ("    " + $_) -ForegroundColor DarkGray
    }
}

if (-not (Start-HostsSession $game)) {
    Write-Err2 "Could not apply hosts, so the game is not started. Stop the fake server with [3]."
    return
}

if ($NoLaunch) { Write-Info ("Skipping game launch (-NoLaunch). hosts is undone if the game is not started within 5 minutes"); return }
if (-not $game) { return }

if (Test-GameRunning) {
    Write-Warn2 "The game is already running, not starting another."
} else {
    $exe = Join-Path $game "MonsterHunterWilds.exe"
    $pm = Get-GamePatchMode $game
    if ((Get-LaunchPref) -eq "steam") {
        if ($pm -eq "patched" -or $pm -eq "partial") {
            Write-Warn2 "Launch mode is 'Run via Steam' but the game files are patched. Do menu [6] -> 2 again."
        }
        Write-Info ("Starting game: Steam (steam://rungameid/" + $BETA_APPID + ")")
        Start-GameByPref $game
        Write-Ok "Asked Steam to start the game"
        Write-Info "  If Steam shows 'game not released', switch to menu [6] -> 1 (run exe directly)."
    } elseif (Test-Path $exe) {
        $sif = Get-SteamInputFixState $game
        if ($sif -in @("none", "outdated")) { [void](Install-SteamInputFix $game) }
        if ($pm -and $pm -ne "patched") {
            Write-Warn2 ("Game patch state is '" + $pm + "'. If the game closes immediately, run [1] Install again (always after an integrity check).")
        }
        if ((Get-LaunchPref) -eq "shortcut") { Write-Info "Starting game: Steam shortcut" } else { Write-Info ("Starting game: " + $exe) }
        Start-GameByPref $game
        Write-Ok "Game started"
        Write-Info "  If it crashes right away but starts from Steam's Play button on your account, use menu [6] -> 2 (Run via Steam)."
    } else {
        Write-Err2 ("File not found: " + $exe)
    }
}

Write-Info ""
Write-Info "Logs: _b\logs\server.out   |   _b\logs\ws_*.log   (menu [9] -> 4)"
Write-Info "Quit from the in-game menu so the game saves. Closing this window keeps the server running."
Write-Info "hosts is undone automatically when you close the game (the main game then just works)."
