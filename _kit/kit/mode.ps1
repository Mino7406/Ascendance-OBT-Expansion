param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "Change launch mode"

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) { Write-Err2 ("Game folder not found"); return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 ("No Python yet. Run [1] Install first"); return }
$patch = Join-Path $P.Tools "patch_exe.py"

$pref = Get-LaunchPref
$pm = Get-GamePatchMode $game
$pmText = switch ($pm) {
    "patched"  { "patched (for running the exe directly)" }
    "original" { "original (for running via Steam)" }
    "partial"  { "partly patched (needs fixing)" }
    "unknown"  { "unsupported game version" }
    default    { "could not check" }
}
Write-Info ("Game folder : " + $game)
Write-Info ("Current mode: " + $(switch ($pref) { "steam" { "Run via Steam" } "shortcut" { "Run via Steam shortcut" } default { "Run exe directly (default)" } }))
Write-Info ("Game files  : " + $pmText)
Write-Info ""
Write-Info ("  [1] Run exe directly (default)" + $(if ($pref -eq "direct") { "            <- current" } else { "" }))
Write-Info "      For accounts where Steam's Play button shows 'game not released'."
Write-Info "      Patches the game exe (4 spots, can be undone) and creates steam_appid.txt."
Write-Info ""
Write-Info ("  [2] Run via Steam" + $(if ($pref -eq "steam") { "                         <- current" } else { "" }))
Write-Info "      For accounts where the beta still starts from Steam's Play button."
Write-Info "      Use this if mode [1] crashes right away (crash report window)."
Write-Info "      Restores the original game files and starts the game through Steam."
Write-Info ""
Write-Info ("  [3] Run via Steam shortcut (not recommended)" + $(if ($pref -eq "shortcut") { "  <- current" } else { "" }))
Write-Info "      Same as [1], but starts through a shortcut added to Steam as a 'Non-Steam Game'."
Write-Info "      In this mode the game attaches to Steam under another ID, so most pads do not work."
Write-Info "      Pads work in [1] (the kit's gamepad fix winmm.dll makes them work without the main game)."
Write-Info ""
$sel = Read-Host "  Choose a number (just Enter = back)"

if (($sel -in @("1", "2", "3")) -and (Test-GameRunning)) {
    Write-Err2 "Close the game completely first"
    return
}

function Invoke-Patch([string]$arg) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $py $patch --game $game $arg 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    $ErrorActionPreference = $prev
}

switch ($sel) {
    "1" {
        Invoke-Patch "--install"
        if ((Get-GamePatchMode $game) -eq "patched") {
            Set-LaunchPref "direct"
            [void](Install-SteamInputFix $game)
            Write-Ok "Switched to running the exe directly. Start with [2] Start."
        } else {
            Write-Err2 "Could not patch the game files. Check the messages above."
        }
    }
    "2" {
        Invoke-Patch "--uninstall"
        if ((Get-GamePatchMode $game) -eq "original") {
            Set-LaunchPref "steam"
            [void](Uninstall-SteamInputFix $game)
            Write-Ok "Switched to Steam launch mode. Start with [2] Start."
            Write-Info "  (you can also start the fake server and then press Play in Steam yourself)"
            Write-Info "  If Steam shows 'game not released', this account must use mode [1]."
        } else {
            Write-Err2 "Could not restore the original game files."
            Write-Info "  Steam -> right-click the game -> Properties -> Installed Files -> 'Verify integrity of game files', then try again."
        }
    }
    "3" {
        Invoke-Patch "--install"
        if ((Get-GamePatchMode $game) -ne "patched") {
            Write-Err2 "Could not patch the game files. Check the messages above."
            break
        }
        Set-LaunchPref "shortcut"
        [void](Install-SteamInputFix $game)
        Write-Ok "Switched to Steam shortcut launch mode."
        $sc = Find-GameShortcut $game
        if ($sc) {
            Write-Ok ("Steam shortcut found: " + $sc.Name + "  (account " + $sc.Account + ")")
            Write-Info "  [2] Start will now launch the game through this shortcut."
        } else {
            Write-Warn2 "Could not find the game shortcut in Steam yet."
            Write-Info "  The kit can add a 'Non-Steam Game' shortcut to Steam automatically."
            Write-Info "  If Steam is running it closes for a moment and starts again (downloads and chat pause briefly)."
            $yn = Read-Host "  Add it automatically? (y/n)"
            if ($yn -match '^[yY]') {
                [void](Invoke-GameShortcutChange $game)
                $sc = Find-GameShortcut $game
            }
            if ($sc) {
                Write-Ok ("Steam shortcut found: " + $sc.Name + "  (account " + $sc.Account + ")")
                Write-Info "  [2] Start will now launch the game through this shortcut."
            } else {
                Write-ShortcutHowTo $game
                Write-Info "  Without a shortcut, [2] Start launches the exe directly as before."
            }
        }
    }
    default { Write-Info "Going back" }
}
