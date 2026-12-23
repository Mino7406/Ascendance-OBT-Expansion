param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
Invoke-KitCleanup

Write-Head "Install"

# ---- 1. Python ----
# The ZIP ships its own Python with msgpack, h2 and cryptography in _runtime\python. Nothing is downloaded or installed.
Write-Info "[1/5] Checking Python"
$py = Get-PythonExe
if (-not $py -or -not (Test-PythonImport "import msgpack, h2, cryptography")) {
    Write-Err2 "The Python that comes with this kit is missing or damaged (folder _runtime\python)."
    Write-Info "  Extract the whole ZIP again and run [1] from there. If files disappear, check your antivirus history."
    Write-Info "  If it keeps failing, run Diagnose.cmd."
    return
}
$ver = (& $py -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null)
Write-Ok ("Python " + $ver + "  " + $py)
Write-Ok "Python packages ready (msgpack, h2, cryptography)"

Write-Info "[2/5] Creating certificates (reused if present)"
$mk = Join-Path $P.Certs "make_certs.py"
if (-not (Test-Path $mk)) { Write-Err2 ("File not found: " + $mk); return }
& $py $mk 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }

$defCrt = Join-Path $P.Certs "leaf\_default.crt"
$defKey = Join-Path $P.Certs "leaf\_default.key"
if ((Test-Path $defCrt) -and (Test-Path $defKey)) {
    Write-Ok "Default server certificate ready"
} else {
    Write-Warn2 "No default server certificate. Will try again on [2] Start"
}

Write-Info "[3/5] Trusting the root certificate (click 'Yes' on the security warning)"
$caPath = Join-Path $P.Certs "ca\rootCA.crt"
if (Test-CaInstalled) {
    Write-Ok "The root certificate is already trusted"
} elseif ((@(Get-InstalledCaThumbprints).Count -gt 0) -and (Test-Path $caPath)) {
    Write-Warn2 "Only an old version of the certificate is trusted, registering this folder's new certificate"
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok "Root certificate registered" }
    else { Write-Err2 "Registration failed (you need to click 'Yes' on the security warning). Run [1] again" }
} elseif (Test-Path $caPath) {
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok "Root certificate registered" }
    else { Write-Err2 "Registration failed. Run [1] again (click 'Yes' on the security warning)" }
} else { Write-Err2 ("File not found: " + $caPath) }

Write-Info "[4/5] hosts (point Capcom server addresses to this PC)"
Write-Ok "hosts is applied only while the game runs via [2] and is undone automatically when you close the game"
if ((Test-HostsConfigured) -and -not (Get-HostsSessionPid) -and -not (Test-GameRunning)) {
    Write-Warn2 "hosts is still permanently on from an old version (causes R1152 in the main game). Removing it"
    [void](Stop-HostsSession)
}

Write-Info "[5/5] Patching the game exe (Steam check bypass)"
$patch = Join-Path $P.Tools "patch_exe.py"
$game = Get-GameDir -Override $GameDir -Interactive
if ($game) { Save-GameDir $game }
if ($game -and (Test-Path $patch) -and ((Get-LaunchPref) -eq "steam")) {
    Write-Ok "Launch mode is 'Run via Steam', so game files are not patched (change it in menu [6])"
    & $py $patch --game $game --uninstall 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    [void](Uninstall-SteamInputFix $game -Quiet)
} elseif ($game -and (Test-Path $patch)) {
    & $py $patch --game $game --install 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    [void](Install-SteamInputFix $game)
    Write-Info "  Note: if the game crashes right away with this mode but starts from Steam's Play button on your account, choose 'Run via Steam' in menu [6]."
} elseif (-not $game) {
    Write-Warn2 "Game folder not found, skipping the game patch. Run [1] again and drag in the game folder"
} else {
    Write-Warn2 ("File not found: " + $patch)
}

Write-Head "Install result"
Write-Info ("Certificate: " + $(if (Test-CaInstalled) { "OK" } else { "not set" }))
Write-Info "hosts : applied only while playing (click 'Yes' on the administrator prompt)"
Write-Info ""
Write-Info "Next: choose [2] Start in the menu."
