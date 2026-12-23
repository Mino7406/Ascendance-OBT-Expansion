# Menu [C]: temporary camps of three regions, all set up or all removed (user 2026-12-22: taken out of [+]).
#  Set up: the camp limit file first (content.py --camp-limits on, that one file only; exit 4 = [+] was never run and
#          nothing was changed), then temp_camps.py writes the kit character's save after a backup.
#  Remove: temp_camps.py --remove first; only when it succeeded the limit file goes back to the beta's (off).
#  The main game's save is never opened. Exit 0 done, 1 failed, 10 back (the menu does not pause).
. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$camp = Join-Path $P.Tools "temp_camps.py"
$content = Join-Path $P.Tools "content.py"

function Stop-IfGameRunning {
    if (Test-GameRunning) {
        Write-Err2 "Close the game first. Nothing was changed."
        exit 1
    }
}

Write-Head "Temporary camps (Windward Plains / Oilwell Basin / Skybound Eyrie)"
Stop-IfGameRunning
$game = Get-GameDir -Interactive
if (-not $game) { exit 1 }
$py = Get-PythonExe
if (-not $py) {
    Write-Err2 "Run [1] Install to set up Python."
    exit 1
}
& $py -B -u $camp --game $game --status
$code = $LASTEXITCODE
if ($code -eq 2) {
    Write-Warn2 "No kit save or character yet. Start the game with [2], make a character, then try again."
    exit 0
}
if ($code -ne 0) {
    Write-Err2 "Could not read the camps. See the message above."
    exit 1
}
Write-Info ""
Write-Info "[1]  Set up all   a camp at every temporary camp spot, camp limits raised to 13 / 8 / 10"
Write-Info "[2]  Remove all   take down every temporary camp, camp limits back to the beta default"
Write-Info "[0]  Back"
Write-Info "Only the kit character's save is changed, after a backup. The main game's save is not touched."
Write-Info ""
$sel = ""
while ($sel -notmatch '^[012]$') { $sel = ([string](Read-Host "  Choose a number")).Trim() }
if ($sel -eq "0") { exit 10 }

if ($sel -eq "1") {
    Stop-IfGameRunning
    & $py -B -u $content --game $game --camp-limits on
    $code = $LASTEXITCODE
    if ($code -eq 4) {
        Write-Warn2 "Install the additional monsters with menu [+] first. Nothing was changed."
        exit 1
    }
    if ($code -ne 0) {
        Write-Err2 "Could not raise the camp limits, so no camp was set up. See the message above."
        exit 1
    }
    & $py -B -u $camp --game $game
    if ($LASTEXITCODE -ne 0) {
        Write-Err2 "Could not set up the temporary camps. See the message above."
        exit 1
    }
    Write-Ok "All temporary camps are set up"
    exit 0
}

$yn = ""
while ($yn -notmatch '^[yYnN]$') {
    $yn = ([string](Read-Host "  This removes every temporary camp, including those you placed yourself. Continue? (Y/N)")).Trim()
}
if ($yn -match '^[nN]$') {
    Write-Info "Stopped. Nothing was changed."
    exit 0
}
Stop-IfGameRunning
& $py -B -u $camp --game $game --remove
if ($LASTEXITCODE -ne 0) {
    Write-Err2 "Could not remove the temporary camps. The camp limits were left as they are. See the message above."
    exit 1
}
& $py -B -u $content --game $game --camp-limits off
if ($LASTEXITCODE -ne 0) {
    Write-Err2 "The camps were removed, but the camp limits could not be restored. Run Remove all in [C] once more."
    exit 1
}
Write-Ok "All temporary camps are removed"
exit 0
