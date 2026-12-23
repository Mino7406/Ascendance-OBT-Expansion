param([switch]$AfterUpdate)
. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
if ($AfterUpdate) {
    $mark = Join-Path $P.Logs "content_checked.txt"
    $ver = Get-KitVersion
    if ((Test-Path -LiteralPath $mark) -and (([IO.File]::ReadAllText($mark)).Trim() -eq $ver)) { exit 0 }
    if (Test-GameRunning) { exit 0 }                 # asked at the next menu start, with the game closed
    $game = Get-GameDir
    $py = Get-PythonExe
    # never installed with [+] (server only): no question
    if (-not $game -or -not $py -or -not (Test-Path -LiteralPath (Join-Path $game "_offline_lab_content\installed.json"))) { exit 0 }
    & $py -B (Join-Path $P.Tools "content.py") --game $game --pending | Out-Null
    $code = $LASTEXITCODE
    if ($code -ne 0 -and $code -ne 20) { exit 0 }    # could not check: ask again next time
    New-Item -ItemType Directory -Force -Path $P.Logs | Out-Null
    [IO.File]::WriteAllText($mark, $ver)
    if ($code -eq 0) { exit 0 }
    cls
    Write-Head "Additional monsters update"
    $yn = Read-Host "  Additional monsters were updated. Install them now? (Y/N, Enter = install)"
    if ($yn -match '^[nN]') {
        Write-Info "You can install them later with menu [+]."
        Start-Sleep -Seconds 2
        exit 0
    }
}
Write-Head "Install or repair additional content"
if (Test-GameRunning) {
    Write-Err2 "Close the game first."
    exit 1
}
$game = Get-GameDir -Interactive
if (-not $game) { exit 1 }
Save-GameDir $game
$py = Get-PythonExe
if (-not $py) {
    Write-Err2 "Run [1] Install to set up Python."
    exit 1
}
Write-Info "Only the beta will be modified. No changes to the main game or saves."
Write-Info "The first install needs two official files in the _downloads folder. Nothing is downloaded for you."
Write-Info ("  " + $game)
# Optional packs (tests, off by default): show each with its state and let one be switched.
$extra = @()
$data = Join-Path (Split-Path $P.Tools -Parent) "content"
$optFile = Join-Path $game "_offline_lab_content\options.json"
$on = @()
if (Test-Path -LiteralPath $optFile) {
    $on = @((Get-Content -LiteralPath $optFile -Raw -Encoding UTF8 | ConvertFrom-Json).optional)
}
$opts = @()
foreach ($id in (Get-Content -LiteralPath (Join-Path $data "packs.json") -Raw -Encoding UTF8 | ConvertFrom-Json)) {
    $pk = Get-Content -LiteralPath (Join-Path $data ($id + ".json")) -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($pk.camp) { continue }       # the camp limit pack: menu [C] switches it; [+] keeps it as it is
    if ($pk.optional) {
        $title = $pk.name.en
        $opts += ,@($id, $title, ($on -contains $id))
    }
}
if ($opts.Count -gt 0) {
    Write-Info "Optional items (tests, off by default):"
    for ($i = 0; $i -lt $opts.Count; $i++) {
        $state = if ($opts[$i][2]) { "on" } else { "off" }
        Write-Info ("  [" + ($i + 1) + "] " + $opts[$i][1] + "  ·  " + $state)
    }
    $sel = Read-Host "  Number to switch on or off (just Enter = install as is)"
    if ($sel -match '^[0-9]+$' -and [int]$sel -ge 1 -and [int]$sel -le $opts.Count) {
        $o = $opts[[int]$sel - 1]
        $extra = @("--option", ($o[0] + "=" + $(if ($o[2]) { "off" } else { "on" })))
    }
}
# content.py exits with 3 when it cannot find the main game (or the folder given is not it):
# ask for the folder and run again with --retail until it is accepted or the user just presses Enter.
$retailArg = @()
while ($true) {
    & $py -B -u (Join-Path $P.Tools "content.py") --game $game @extra @retailArg
    $code = $LASTEXITCODE
    if ($code -ne 3) { break }
    $retailArg = @()
    Write-Warn2 "Enter the main game folder: the one with MonsterHunterWilds.exe. Example: D:\SteamLibrary\steamapps\common\MonsterHunterWilds"
    while ($retailArg.Count -eq 0) {
        $raw = (Read-Host "  Main game folder (just Enter = cancel)").Trim().Trim('"')
        if (-not $raw) { break }
        if ((Test-Path -LiteralPath (Join-Path $raw "MonsterHunterWilds.exe") -PathType Leaf) -and
            (Test-Path -LiteralPath (Join-Path $raw "re_chunk_000.pak") -PathType Leaf)) {
            $retailArg = @("--retail", $raw)
        } else {
            Write-Warn2 ("MonsterHunterWilds.exe and re_chunk_000.pak are not in this folder: " + $raw)
        }
    }
    if ($retailArg.Count -eq 0) { break }
}
if ($code -ne 0) {
    Write-Err2 "Installation failed. See the message above."
    exit 1
}
Write-Ok "Additional content verified"
if ($AfterUpdate) { exit 11 }
