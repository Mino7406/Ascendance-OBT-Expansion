param([switch]$All)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "Reset (back to the state before this tool)"
Write-Info "  Undoes everything this tool changed, so the game starts normally for the next beta or the full release:"
Write-Info "    1) Stop the fake server"
Write-Info "    2) Remove hosts entries (an administrator prompt appears -> 'Yes')"
Write-Info "    3) Untrust the certificate"
Write-Info "    4) Restore the original game exe + delete steam_appid.txt and winmm.dll (gamepad fix)"
Write-Info "    5) Reset the launch mode to default"
Write-Info "    [+] Restore optional content files and keep pre-existing mods"
Write-Info "  The kit save (character) is asked about separately at the end. The main-game save is never touched."
$game = Get-GameDir
$py = Get-PythonExe
$camps = Join-Path $P.Tools "temp_camps.py"
if ($game -and $py -and (Test-Path -LiteralPath $camps)) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "SilentlyContinue"
    & $py -B $camps --game $game --over-limit 2>$null | Out-Null
    $campRc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($campRc -eq 5) {
        Write-Warn2 "More temporary camps are set than the beta's default limit, and a reset leaves them in the save. To take them down, run [C] -> [2] first."
    }
}
Write-Info ""
$yn = Read-Host "  Type YES to continue (capital letters)"
if ($yn -ne "YES") { Write-Info ("Cancelled"); return }

if (Test-GameRunning) { Write-Err2 ("Close the game completely first (the exe cannot be restored while the game is running)"); return }

if ($game -and (Test-Path -LiteralPath (Join-Path $game "_offline_lab_content"))) {
    if (-not $py) { Write-Err2 ("Python is required to restore optional content."); return }
    & $py -B -u (Join-Path $P.Tools "content.py") --game $game --remove
    if ($LASTEXITCODE -ne 0) { Write-Err2 ("Could not restore optional content. See above."); return }
}

Write-Info ""
Write-Info "[1/5] Stopping the fake server"
$sp = Get-StubPid
if ($sp) { Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue; Write-Ok ("Stopped PID " + $sp) }
else { Write-Info "already off" }

# ---- 2. hosts ----
Write-Info ""
Write-Info "[2/5] Removing hosts entries"
if (Get-HostsSessionPid) { [void](Stop-HostsSession -Quiet) }
if (Test-HostsConfigured) {
    $hs = Join-Path $P.Tools "uninstall_hosts.ps1"
    try {
        Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" -Wait -ErrorAction Stop
        Start-Sleep -Seconds 1
        if (Test-HostsConfigured) { Write-HostsStuckHelp }
        else { Write-Ok "Removed" }
    } catch {
        Write-Err2 ("The administrator prompt was declined: " + $_.Exception.Message)
        Write-Info "  Run [7] again and click 'Yes' on the administrator prompt"
    }
} else { Write-Info "was not set" }

Write-Info ""
Write-Info "[3/5] Untrusting the certificate"
if (@(Get-InstalledCaThumbprints).Count -gt 0) {
    $ca = Join-Path $P.Tools "uninstall_ca.ps1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $ca
    if (@(Get-InstalledCaThumbprints).Count -gt 0) { Write-Warn2 "Still there. Remove 'MHWilds Beta Offline' in certmgr.msc" } else { Write-Ok "Removed" }
} else { Write-Info "was not there" }

Write-Info ""
Write-Info "[4/5] Restoring the original game exe"
$restoreFailed = $false
if (-not $game) {
    Write-Warn2 "Game folder not found. Restore it with Steam -> right-click the game -> Properties -> Installed Files -> 'Verify integrity of game files'"
    $restoreFailed = $true
} elseif (-not $py) {
    Write-Warn2 "No Python, so it could not be restored directly. Use Steam's 'Verify integrity of game files'"
    $restoreFailed = $true
} else {
    $patch = Join-Path $P.Tools "patch_exe.py"
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    & $py $patch --game $game --uninstall 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    $ErrorActionPreference = $prev
    if (-not (Uninstall-SteamInputFix $game)) { $restoreFailed = $true }
    $pm = Get-GamePatchMode $game
    if ($pm -eq "original") { Write-Ok "Restored the original" }
    else {
        Write-Warn2 ("Game file state: " + $pm + ". Please run Steam's 'Verify integrity of game files' once")
        $restoreFailed = $true
    }
}

Write-Info ""
Write-Info "[5/5] Resetting the launch mode"
$lm = Join-Path $P.Core "launch_mode.txt"
if (Test-Path -LiteralPath $lm) { Remove-Item -LiteralPath $lm -Force; Write-Ok "Reset to default (run exe directly)" }
else { Write-Info "already default" }
Remove-Item -LiteralPath (Get-GameDirFile) -Force -ErrorAction SilentlyContinue
if ($game -and ($sc = Find-GameShortcut $game)) {
    if ($sc.Name -eq $KIT_SHORTCUT_NAME) {
        [void](Invoke-GameShortcutChange $game -Remove)
    } else {
        Write-Info ("  Remove the shortcut '" + $sc.Name + "' you added to Steam yourself: right-click it in the Steam library -> Manage -> 'Hide this game' or remove the shortcut")
    }
}

Write-Info ""
Write-Head "Delete the kit save too?"
$reset = Join-Path $P.Tools "reset_save.py"
if (-not $py) {
    Write-Info "No Python, so the save is kept"
} else {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $list = @(& $py $reset --backup-root $P.Root --list 2>&1)
    $listRc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    $list | ForEach-Object { Write-Info ("  " + $_) }
    if ($listRc -eq 3) {
    } else {
        Write-Info ""
        Write-Info "  If you delete the character made or imported with this tool (kit save), you create a new one next time you start with [2]."
        Write-Info "  It is backed up to the _backup_save folder first, so you can restore it later."
        Write-Info "  The main-game save and the official beta save are not deleted."
        $ans = Read-Host "  Type YES to delete the kit save too (just Enter = keep the save)"
        if ($ans -eq "YES") {
            $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
            & $py $reset --backup-root $P.Root --delete 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
            $rc = $LASTEXITCODE
            $ErrorActionPreference = $prev
            if ($rc -eq 0) { Write-Ok "Kit save deleted (backup in _backup_save)" } else { Write-Err2 "Could not delete the kit save. Check the messages above" }
        } else { Write-Info "Keeping the save" }
    }
}

Write-Head "Done"
if ($restoreFailed) { Write-Warn2 "Please finish restoring the game exe with Steam's 'Verify integrity of game files'" }
Write-Info "The game is now back to the state before this tool. For the next beta or the full release, just start it from Steam."
Write-Info "To use this tool again, start with [1] Install."
Write-Info "The original hosts backup stays in _b\tools\hosts.bak_offline, logs in _b\logs."
