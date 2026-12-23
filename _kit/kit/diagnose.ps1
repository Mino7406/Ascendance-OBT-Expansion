# Diagnosis (Diagnose.cmd): checks step by step what blocks the kit and copies the result to the clipboard.
# Changes nothing: it only reads and tests the connection to this PC.
. (Join-Path $PSScriptRoot "common.ps1")
$ErrorActionPreference = "Continue"
$P = Get-KitPaths

$report = New-Object System.Collections.Generic.List[string]
$fails  = New-Object System.Collections.Generic.List[string]

function Add-Line([string]$text, [string]$color = "Gray") {
    $report.Add($text)
    Write-Host $text -ForegroundColor $color
}
function Pass([string]$name, [string]$detail = "") { Add-Line ("  [ OK ] " + $name + $(if ($detail) { " - " + $detail } else { "" })) Green }
function Warn([string]$name, [string]$detail = "") { Add-Line ("  [WARN] " + $name + $(if ($detail) { " - " + $detail } else { "" })) Yellow }
function Fail([string]$name, [string]$detail, [string]$fix) {
    Add-Line ("  [PROBLEM] " + $name + " - " + $detail) Red
    if ($fix) { Add-Line ("         → " + $fix) Red; $fails.Add($name + ": " + $fix) }
}
function Section([string]$t) { Add-Line ""; Add-Line ("■ " + $t) Cyan }

Add-Line ("===== " + (Get-KitName) + ": diagnosis =====") Cyan
Add-Line ("Version: " + (Get-KitVersion))
Add-Line ("Time: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "   Windows " + [Environment]::OSVersion.Version)

Section "1. Program folder"
Add-Line ("  Location: " + $P.Root)
if ($P.Root -match '[()!&%^]') {
    Warn "Special characters in folder path" ("Recommended: move it to a path without brackets or ! & % ^ (e.g. Desktop\" + (Get-KitName FILE) + ")")
} else { Pass "Folder path" }
$startCmd = Join-Path $P.Kit "Start.cmd"
if (Test-Path $startCmd) {
    $raw = [System.IO.File]::ReadAllBytes($startCmd)
    $lf = ($raw | Where-Object { $_ -eq 10 }).Count
    $cr = ($raw | Where-Object { $_ -eq 13 }).Count
    if ($cr -lt $lf) {
        Fail "Start.cmd line endings broken" "This is an old ZIP (the menu behaves strangely)" "Download a fresh ZIP from the GitHub Releases page and start over"
    } else { Pass "Start.cmd file" }
}

Section "2. Python"
$py = Get-PythonExe
if (-not $py) {
    Fail "No Python" "No usable Python (3.9 or newer)" "Extract the whole ZIP again (the kit ships its own Python in _runtime\python)"
} else {
    $ver = (& $py -c "import sys;print('%d.%d.%d'%sys.version_info[:3])" 2>$null)
    Pass "Python" ($ver + "  " + $py)
    if (Test-PythonImport "import msgpack, h2, cryptography") { Pass "Packages (msgpack, h2, cryptography)" }
    else { Fail "Packages missing" "Some of msgpack/h2/cryptography are missing" "Extract the whole ZIP again (check your antivirus history if files disappear)" }
}

Section "3. Certificate"
$oldCas = @(Get-InstalledCaThumbprints)
if (Test-CaInstalled) { Pass "Root certificate installed" }
elseif ($oldCas.Count -gt 0) {
    Fail "Only an old certificate is installed" "A fresh ZIP creates a new certificate, but only the old one is trusted" "Start.cmd -> 1 again (click 'Yes' on the security warning this time)"
} else { Fail "No root certificate" "You may have clicked 'No' on the certificate warning during install" "Start.cmd -> 1 again, click 'Yes' on the certificate warning" }
$leaf = Join-Path $P.Certs "leaf\_default.crt"
if (Test-Path $leaf) { Pass "Server certificate file" } else { Warn "No server certificate file" "Created when you press Start.cmd -> 1 or 2" }

Section "4. Address redirect (hosts)"
$blockIPs = @(Get-HostsBlockIPs)
$hostsOn = Test-HostsConfigured
$hostsSession = Get-HostsSessionPid
$hostsLog = (Get-HostsSessionFiles).Log
if ($hostsOn -and -not (Test-HostsValid)) {
    Fail "Wrong hosts address" ("hosts contains " + ($blockIPs -join ", ") + " (bug in an old version)") "Start.cmd -> 3 to clear it, then 2"
} elseif ($hostsOn -and ($hostsSession -or (Test-GameRunning))) {
    Pass "hosts active" (($blockIPs -join ", ") + $(if ($hostsSession) { "  helper PID " + $hostsSession } else { "" }))
} elseif ($hostsOn) {
    Warn "hosts left over" "The game is closed but hosts is still on -> main game gets R1152. Start.cmd -> 3 to clear"
} else {
    Pass "hosts off (normal)" "Applied only while the game runs via Start.cmd -> 2"
}
if (Test-Path $hostsLog) {
    Add-Line "    Recent hosts helper log:"
    Get-Content $hostsLog -Tail 4 -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Add-Line ("      " + $_) }
}
if (-not $hostsOn) {
    Add-Line "    (hosts is off, so the address check was skipped. Run the diagnosis with the game running to check it)"
} else {
$names = @("hjm.rebe.capcom.com", "mtm.rebe.capcom.com", "api.obt.wilds.monsterhunter.com")
$dnsBad = @()
foreach ($n in $names) {
    try {
        $ips = [System.Net.Dns]::GetHostAddresses($n) | ForEach-Object { $_.IPAddressToString }
        $ipText = ($ips -join ", ")
        if ($ips -contains "127.0.0.1") { Add-Line ("    " + $n + " → " + $ipText) }
        else { Add-Line ("    " + $n + " → " + $ipText + "   <- not this PC (127.0.0.1)") Red; $dnsBad += $n }
    } catch {
        Add-Line ("    " + $n + " -> lookup failed") Red; $dnsBad += $n
    }
}
if ($dnsBad.Count -eq 0) { Pass "Addresses point to this PC" }
else { Fail "Addresses go to the real servers" "hosts not applied" "Turn off antivirus hosts protection, VPN and game boosters -> Start.cmd -> 2" }
}

Section "5. Proxy"
try {
    $is = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction Stop
    if ($is.ProxyEnable -eq 1) { Warn "Windows proxy on" ([string]$is.ProxyServer + "  (may have been turned on by a VPN or bypass program)") }
    elseif ($is.AutoConfigURL) { Warn "Automatic proxy config (PAC) present" ([string]$is.AutoConfigURL) }
    else { Pass "Windows proxy off" }
} catch { Warn "Could not check proxy settings" }
try {
    $wb = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Internet Settings\Connections" -Name WinHttpSettings -ErrorAction Stop).WinHttpSettings
    $flags = [BitConverter]::ToInt32($wb, 8)
    $plen  = [BitConverter]::ToInt32($wb, 12)
    if ($flags -band 2 -and $plen -gt 0) { Warn "WinHTTP proxy on" ([Text.Encoding]::ASCII.GetString($wb, 16, $plen)) }
    else { Pass "No WinHTTP proxy" }
} catch { Pass "No WinHTTP proxy" }

Section "6. Fake server"
$stubPid = Get-StubPid
if ($stubPid) { Pass "Server running" ("PID " + $stubPid + "  " + (Get-StubAddress)) }
else {
    $owner = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($owner) {
        $pn = (Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Fail "Another program is using port 443" ([string]$pn + " (PID " + $owner.OwningProcess + ")") "Close that program, then Start.cmd -> 2"
    } else {
        Warn "Server off" "Before playing, Start.cmd -> 2 (for an accurate result, start the server and diagnose again)"
    }
}
if ($stubPid -and -not $hostsOn) {
    Add-Line "    (hosts is off, so the HTTPS test was skipped. Run the diagnosis with the game running to test it)"
} elseif ($stubPid -and $dnsBad.Count -gt 0) {
    Add-Line "    (the game's server addresses do not point to this PC, so the HTTPS test was skipped. Nothing is sent to the real servers)"
} elseif ($stubPid) {
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 -Uri "https://hjm.rebe.capcom.com/systems/EAR-BX-WW/00010000/system.json"
        if ($r.StatusCode -eq 200 -and $r.Content -match "custom_property") { Pass "HTTPS connection test" "Fake server responds normally" }
        else { Fail "HTTPS connection test" ("Unexpected response (" + $r.StatusCode + ")") "Traffic is going to the real server or another program. Turn off VPN, proxy and boosters" }
    } catch {
        $m = $_.Exception.Message
        if ($m -match "trust|\uC2E0\uB8B0|SSL|TLS|certificate|\uC778\uC99D\uC11C") { Fail "HTTPS connection test" ("Certificate error: " + $m) "Start.cmd -> 1 again, click 'Yes' on the certificate warning" }
        else { Fail "HTTPS connection test" $m "Turn off VPN, proxy and boosters, then Start.cmd -> 3 -> 2" }
    }
}

Section "7. Game"
$game = Get-GameDir
if (-not $game) {
    Fail "Game folder not found" "Could not find it in the Steam libraries automatically" "Start.cmd -> 1, and drag the game folder in when asked"
} else {
    Pass "Game folder" $game
    $pref = Get-LaunchPref
    $appid = Join-Path $game "steam_appid.txt"
    if ($pref -eq "steam") {
        $pm = Get-GamePatchMode $game
        if ($pm -eq "original") { Pass "Launch mode" "Run via Steam (original game files)" }
        elseif ($pm -eq "unknown") { Fail "Different game exe version" "Unsupported version" "Verify integrity of game files in Steam" }
        else { Fail "Launch mode and game files do not match" ("Launch mode is Steam but game file state is " + $pm) "Start.cmd -> 6 -> 2 again" }
    } else {
    if ($pref -eq "shortcut") {
        $sc = Find-GameShortcut $game
        if ($sc) { Pass "Launch mode" ("Run via Steam shortcut - shortcut: " + $sc.Name) }
        else { Warn "No Steam shortcut" "Launch mode is 'Steam shortcut' but no shortcut was found, so the exe is started. Steam -> Add a Game -> Add a Non-Steam Game -> MonsterHunterWilds.exe, then restart Steam" }
    } else {
    Pass "Launch mode" "Run exe directly (default) - if it crashes right away but works from Steam's Play button, Start.cmd -> 6 -> 2"
    }
    $sif = Get-SteamInputFixState $game
    switch ($sif) {
        "installed" { Pass "Gamepad fix (winmm.dll)" "applied" }
        "other"     { Warn "Gamepad fix not applied" "Another mod's winmm.dll is in the game folder - pads may not work without the main game installed" }
        default     { Warn "Gamepad fix not applied" ("winmm.dll state: " + $sif + " - pads may not work without the main game installed (re-applied automatically on [2] Start)") }
    }
    if (Test-Path $appid) {
        $v = (Get-Content $appid -Raw).Trim()
        if ($v -eq "2246340") { Pass "steam_appid.txt" $v } else { Warn "steam_appid.txt has a different value" $v }
    } else { Fail "No steam_appid.txt" "Steam bypass is not set up (integrity check may have removed it)" "Start.cmd -> 1 again" }
    $patch = Join-Path $P.Tools "patch_exe.py"
    if ($py -and (Test-Path $patch)) {
        $st = & $py $patch --game $game --status 2>&1 | Out-String
        $nPatched = ([regex]::Matches($st, "\bpatched\b")).Count
        $nOrig    = ([regex]::Matches($st, "\borig\b")).Count
        if ($nPatched -ge 4) { Pass "Game exe patch" "All 4 spots applied" }
        elseif ($st -match "unknown") { Fail "Different game exe version" "Unsupported version" "Verify integrity in Steam, then Start.cmd -> 1 again" }
        else { Fail "Game exe not patched" ("patched " + $nPatched + " / original " + $nOrig + "") "Start.cmd -> 1 again (always needed after a Steam integrity check)" }
    }
    }
}
if (Get-Process steam -ErrorAction SilentlyContinue) { Pass "Steam running" }
else { Fail "Steam not running" "The game may close immediately if Steam is not running" "Start Steam, log in, then launch" }
if (Test-GameRunning) { Add-Line "    (game running)" }

Section "8. Programs that may interfere (for reference)"
$pat = '^(steamcommunity_302|Steam\+\+|Watt ?Toolkit|UU.*|uu.*|GameViewer|[Cc]lash.*|v2ray.*|xray|nekoray|sing-box|Fiddler.*|Charles|Proxifier|V3.*|ASDSvc|ALYac.*|AYAgent.*|AYCAgent.*|NetPlus.*|WireGuard.*|openvpn.*|ExpressVPN.*|NordVPN.*|Hamachi.*)$'
$found = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match $pat } |
         Select-Object -ExpandProperty ProcessName -Unique
if ($found) { Warn "running" (($found -join ", ") + "  <- if there are problems, try turning it off for a while") } else { Pass "No known interfering programs" }

Section "9. Fake server log (recent)"
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $log) {
    Warn "No log" "The server has never been started -> Start.cmd -> 2"
} else {
    $lines = Get-Content $log.FullName -Encoding UTF8 -Tail 3000
    $lastStart = ($lines | Select-String "listening on" | Select-Object -Last 1).LineNumber
    if ($lastStart) { $lines = $lines[($lastStart - 1)..($lines.Count - 1)] }
    $hit   = ($lines | Where-Object { $_ -match "\] HIT " }).Count
    $unm   = $lines | Where-Object { $_ -match "UNMATCHED" -and $_ -notmatch "__selftest__" }
    $conn  = ($lines | Where-Object { $_ -match "\] CONN " }).Count
    Add-Line ("  File: " + $log.Name + "   Since the last server start: connections " + $conn + ", responses " + $hit + ", unknown requests " + @($unm).Count + "")
    if ($hit -eq 0) {
        Warn "No game requests reached the server" "If the game was running, it is a hosts/antivirus/VPN problem (see 4-5 above)"
    } else { Pass "Game requests reached the server" }
    if (@($unm).Count -gt 0) {
        Add-Line "  Unknown requests (last 10):" Yellow
        @($unm) | Select-Object -Last 10 | ForEach-Object { Add-Line ("    " + ($_ -replace '^\[[^\]]+\]\s*', '')) Yellow }
    }
}
$err = Join-Path $P.Logs "server.err"
if ((Test-Path $err) -and (Get-Item $err).Length -gt 0) {
    Add-Line "  Server errors (last 8 lines):" Red
    Get-Content $err -Tail 8 | ForEach-Object { Add-Line ("    " + $_) Red }
}

Section "Result"
if ($fails.Count -eq 0) {
    Add-Line "  No major problems found." Green
} else {
    Add-Line ("  Problems: " + $fails.Count + ". Fix them from the top:") Red
    $i = 1
    foreach ($f in $fails) { Add-Line ("   " + $i + ") " + $f) Red; $i++ }
}

$text = ($report -join "`r`n")
if ($env:USERNAME) { $text = $text -replace [regex]::Escape($env:USERNAME), "<user>" }
$out = Join-Path $P.Root "diagnose_result.txt"
try { [System.IO.File]::WriteAllText($out, $text, (New-Object System.Text.UTF8Encoding $true)) } catch { }
$copied = $false
try { Set-Clipboard -Value $text; $copied = $true } catch { }
Write-Host ""
Write-Host ("Result file: " + ($out -replace [regex]::Escape([string]$env:USERNAME), "<user>")) -ForegroundColor Cyan
if ($copied) { Write-Host "The result was copied to the clipboard. Paste it as is when asking for help (Ctrl+V)." -ForegroundColor Cyan }
