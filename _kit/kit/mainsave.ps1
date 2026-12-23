. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "Import main-game save (merge gear, items, money)"

if (Test-GameRunning) { Write-Err2 ("Close the game completely first"); return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 ("Python not found. Run [1] Install first"); return }
if (-not (Test-PythonImport "import cryptography")) { Write-Err2 ("Python package (cryptography) is missing. Run [1] Install first"); return }

Write-Info "Merges the main-game character's weapons, armor, talismans, kinsects, decorations, items, Artian parts, layered unlocks and money"
Write-Info "into the kit character. Things the kit already has stay; only missing ones are added."
Write-Info "The main-game save is only read, never changed. The kit save is backed up before changing."
Write-Info ""
Write-Info "Layered equipment is unlocked at the same time."
Write-Info "  - Armor (male and female) and weapon looks you unlocked in the main game"
Write-Info "  - EX Ciel set (male and female): listed in game only if [+] Main-game monsters is installed too"
Write-Info "  - Looks of the kinsects you own and of their earlier stages"
Write-Info "Already ran [5] in an older version? Run it once more: it fixes female armor looks that stayed locked."
Write-Info ""
$yn = Read-Host "  Import the main-game save? (y/n)"
if ($yn -notmatch '^[yY]') { Write-Info ("Going back"); return }
Write-Info ""

$game = Get-GameDir
$pyArgs = @("-u", (Join-Path $P.Tools "main_save.py"), "--backup-root", $P.Root)
if ((Get-LaunchPref) -eq "steam") {
    Write-Info "Launch mode is 'Run via Steam', so it is merged into the official beta save."
    $pyArgs += "--steam-mode"
} elseif ($game) { $pyArgs += @("--game", $game) }
$prev = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $py @pyArgs
$rc = $LASTEXITCODE
$ErrorActionPreference = $prev

Write-Info ""
if ($rc -eq 0) {
    Write-Ok "Import done. Start the game with [2] Start and check your equipment box and item box."
    Write-Info "  Layered equipment: Tent > Item Box Menu > Manage Equipment > Layered Equipment"
    Write-Info "  The kinsect slot appears only when your primary or secondary weapon is an insect glaive."
    $table = if ($game) { Join-Path $game "natives\stm\gamedesign\common\equip\outerarmordata_mr.user.3" }
    if (-not $table -or -not (Test-Path -LiteralPath $table)) {
        Write-Warn2 "EX Ciel is listed only after installing [+] Main-game monsters (again, if an older version installed it)."
    }
    Write-Info "  To undo, copy the SS4_ files from the newest folder in _backup_save back into the 'kit save' folder shown above."
} else {
    Write-Err2 "Import failed. Check the messages above (the kit save was not changed)."
}
