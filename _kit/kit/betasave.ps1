. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "Import official beta save"

if ((Get-LaunchPref) -eq "steam") {
    Write-Ok "Launch mode is 'Run via Steam', so the game already uses the official beta save. No need to import."
    return
}
if (Test-GameRunning) { Write-Err2 ("Close the game completely first"); return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 ("Python not found. Run [1] Install first"); return }
if (-not (Test-PythonImport "import cryptography")) { Write-Err2 ("Python package (cryptography) is missing. Run [1] Install first"); return }

Write-Info "Moves the character you played in the official beta (looks, gear, items, everything) into the kit save."
Write-Info "The character in the same slot of the kit save is replaced by the beta character (backed up first)."
Write-Info "  Progress made in the kit and main-game gear merged with [5] will be gone from that slot; run [5] again afterwards if needed."
Write-Info ""
$yn = Read-Host "  Import the beta save? (y/n)"
if ($yn -notmatch '^[yY]') { Write-Info ("Going back"); return }
Write-Info ""

$game = Get-GameDir
$pyArgs = @((Join-Path $P.Tools "beta_save.py"), "--backup-root", $P.Root)
if ($game) { $pyArgs += @("--game", $game) }
$prev = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $py @pyArgs 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
$rc = $LASTEXITCODE
$ErrorActionPreference = $prev

Write-Info ""
if ($rc -eq 0) {
    Write-Ok "Import done. Start the game with [2] Start to continue with your beta character."
    Write-Info "  To undo, copy the SS4_ files from the newest folder in _backup_save back into the 'kit save' folder shown above."
} else {
    Write-Err2 "Import failed. Check the messages above (the kit save was not changed)."
}
