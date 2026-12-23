# Shared functions of the menu scripts. Python runs in UTF-8 mode and its output is read as UTF-8 on every Windows language.
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
# Settings and packages of a Python the user has installed must not reach the one that comes with the kit
foreach ($x in "PYTHONHOME", "PYTHONPATH") { Remove-Item -LiteralPath ("Env:" + $x) -ErrorAction SilentlyContinue }
$env:PYTHONNOUSERSITE = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

function Get-KitPaths {
    $kitDir  = Split-Path $PSScriptRoot -Parent          # _kit
    $root    = Split-Path $kitDir -Parent
    return @{
        Kit    = $kitDir
        Root   = $root
        Core   = Join-Path $root "_b"
        Stub   = Join-Path $root "_b\stub"
        Tools  = Join-Path $root "_b\tools"
        Certs  = Join-Path $root "_b\certs"
        Logs   = Join-Path $root "_b\logs"
    }
}

function Get-StubBind {
    $conf = Join-Path (Get-KitPaths).Stub "bind.conf"
    $hostAddr = "127.0.0.1"
    $portAddr = 443
    if (Test-Path $conf) {
        foreach ($line in (Get-Content $conf -Encoding UTF8)) {
            $t = $line.Trim()
            if (-not $t) { continue }
            if ($t.StartsWith("#")) { continue }
            $parts = $t -split '\s+'
            if ($parts.Count -ge 1) { $hostAddr = $parts[0] }
            if ($parts.Count -ge 2) {
                $n = 0
                if ([int]::TryParse($parts[1], [ref]$n) -and $n -gt 0 -and $n -lt 65536) { $portAddr = $n }
            }
            break
        }
    }
    return @{ Host = $hostAddr; Port = $portAddr }
}

function Test-GameRoot([string]$dir) {
    if (-not $dir) { return $false }
    try {
        $probe = Join-Path $dir "MonsterHunterWilds.exe"
        return (Test-Path -LiteralPath $probe -ErrorAction SilentlyContinue)
    } catch {
        return $false
    }
}

$script:DEPOT_REL = "content\app_3065170\depot_3065171"

function Resolve-GameCandidate([string]$pathInput) {
    if (-not $pathInput) { return $null }
    $p = $pathInput.Trim()
    $p = $p.Trim('"').Trim("'").Trim()
    $p = $p -replace "[\r\n]+$", ""
    if (-not $p) { return $null }

    if (Test-GameRoot $p) { return $p }

    $suffixes = @(
        "MonsterHunterWildsBetatest",
        "steamapps\common\MonsterHunterWildsBetatest",
        "common\MonsterHunterWildsBetatest",
        $script:DEPOT_REL,
        ("steamapps\" + $script:DEPOT_REL),
        "depot_3065171"
    )
    foreach ($s in $suffixes) {
        try { $cand = Join-Path $p $s } catch { continue }
        if (Test-GameRoot $cand) { return $cand }
    }

    if ($p -like "*MonsterHunterWilds.exe") {
        $dir = Split-Path $p -Parent
        if (Test-GameRoot $dir) { return $dir }
    }
    return $null
}

function Get-GameDirFile { return (Join-Path (Get-KitPaths).Core "game_dir.txt") }

function Get-SavedGameDir {
    try {
        $f = Get-GameDirFile
        if (-not (Test-Path -LiteralPath $f)) { return $null }
        $d = ([IO.File]::ReadAllText($f)).Trim()
        if (Test-GameRoot $d) { return $d }
    } catch { }
    return $null
}

function Save-GameDir([string]$dir) {
    try { [IO.File]::WriteAllText((Get-GameDirFile), $dir, (New-Object System.Text.UTF8Encoding($false))) } catch { }
}

function Get-GameDir {
    param(
        [string]$Override,
        [switch]$Interactive
    )

    if ($Override) {
        $r = Resolve-GameCandidate $Override
        if ($r) { return $r }
        Write-Warn2 ("MonsterHunterWilds.exe is not in that path: " + $Override)
    }

    $saved = Get-SavedGameDir
    if ($saved) { return $saved }

    $guess = "<GAME_DIR>"
    if (Test-GameRoot $guess) { return $guess }

    $vdfs = @(
        "C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf",
        "C:\Program Files\Steam\steamapps\libraryfolders.vdf"
    )
    foreach ($rk in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam")) {
        try {
            $sp = (Get-ItemProperty -LiteralPath $rk -ErrorAction Stop)
            foreach ($v in @($sp.SteamPath, $sp.InstallPath)) {
                if ($v) { $vdfs += (Join-Path ($v -replace '/', '\') "steamapps\libraryfolders.vdf") }
            }
        } catch { }
    }
    foreach ($vdf in $vdfs) {
        if (-not (Test-Path $vdf)) { continue }
        $txt = Get-Content $vdf -Raw
        foreach ($m in [regex]::Matches($txt, '"path"\s+"([^"]+)"')) {
            $lib = $m.Groups[1].Value -replace '\\\\', '\'
            foreach ($rel in @("steamapps\common\MonsterHunterWildsBetatest", ("steamapps\" + $script:DEPOT_REL))) {
                $cand = Join-Path $lib $rel
                if (Test-GameRoot $cand) { return $cand }
            }
        }
    }

    foreach ($drive in (Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null })) {
        foreach ($rel in @(
            "SteamLibrary\steamapps\common\MonsterHunterWildsBetatest",
            "Steam\steamapps\common\MonsterHunterWildsBetatest",
            "Program Files (x86)\Steam\steamapps\common\MonsterHunterWildsBetatest",
            ("SteamLibrary\steamapps\" + $script:DEPOT_REL),
            ("Steam\steamapps\" + $script:DEPOT_REL),
            ("Program Files (x86)\Steam\steamapps\" + $script:DEPOT_REL)
        )) {
            $cand = Join-Path ($drive.Name + ":\") $rel
            if (Test-GameRoot $cand) { return $cand }
        }
    }

    if (-not $Interactive) { return $null }

    Write-Warn2 "Could not find the game folder automatically. Please tell me where it is."
    Write-Info  "  You can enter any of these:"
    Write-Info  "    - the game folder (where MonsterHunterWilds.exe is)"
    Write-Info  "    - a Steam library folder (where steamapps is)"
    Write-Info  "    - the steamapps folder or the common folder"
    Write-Info  "    - or drag and drop the folder onto this window"
    Write-Info  ""

    for ($i = 0; $i -lt 5; $i++) {
        $raw = Read-Host "  Game folder (just Enter = skip)"
        if (-not $raw) { return $null }
        $r = Resolve-GameCandidate $raw
        if ($r) {
            Write-Ok ("Found: " + $r)
            Save-GameDir $r
            Write-Info "  This folder is remembered, so you will not be asked again."
            return $r
        }
        Write-Err2 "Could not find MonsterHunterWilds.exe in that path. Please try again."
    }
    Write-Err2 "Skipping after several failed attempts."
    return $null
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $pr = New-Object Security.Principal.WindowsPrincipal($id)
    return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

$script:STUB_BIND = Get-StubBind
$script:STUB_HOST = $script:STUB_BIND.Host
$script:STUB_PORT = $script:STUB_BIND.Port

function Get-StubAddress {
    return ($script:STUB_HOST + ":" + $script:STUB_PORT)
}

function Test-StubProcess([int]$processId) {
    if (-not $processId) { return $false }
    try {
        $p = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $processId) -ErrorAction Stop
    } catch {
        return $false
    }
    if (-not $p -or -not $p.CommandLine) { return $false }
    return ($p.CommandLine -match 'stub_server\.py')
}

function Get-StubPid {
    $procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
             Where-Object { $_.CommandLine -and $_.CommandLine -match 'stub_server\.py' }
    if ($procs) { return ($procs | Select-Object -First 1).ProcessId }

    $c = Get-NetTCPConnection -LocalPort $script:STUB_PORT -State Listen -ErrorAction SilentlyContinue |
         Where-Object { $_.LocalAddress -eq $script:STUB_HOST } | Select-Object -First 1
    if ($c -and (Test-StubProcess $c.OwningProcess)) { return $c.OwningProcess }
    return $null
}

function Test-StubRunning {
    return [bool](Get-StubPid)
}

function Get-StubPortOwner {
    $c = Get-NetTCPConnection -LocalPort $script:STUB_PORT -State Listen -ErrorAction SilentlyContinue |
         Where-Object { $_.LocalAddress -eq $script:STUB_HOST } | Select-Object -First 1
    if (-not $c) { return $null }
    $name = "PID " + $c.OwningProcess
    try {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction Stop
        $name = $p.ProcessName + " (PID " + $c.OwningProcess + ")"
    } catch { }
    return $name
}

function Get-Loopback443Owner {
    $c = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue |
         Where-Object { $_.LocalAddress -eq "127.0.0.1" } | Select-Object -First 1
    if (-not $c) { return $null }
    try {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction Stop
        return ($p.ProcessName + " (PID " + $c.OwningProcess + ")")
    } catch { }
    return ("PID " + $c.OwningProcess)
}

function Test-HostsConfigured {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    if (-not (Test-Path $h)) { return $false }
    $t = [System.IO.File]::ReadAllText($h)
    return ($t -match [regex]::Escape("# === MHWilds offline stub begin ==="))
}

function Get-HostsBlockIPs {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    if (-not (Test-Path $h)) { return @() }
    $in = $false; $ips = @()
    foreach ($l in [System.IO.File]::ReadAllLines($h)) {
        if ($l -eq "# === MHWilds offline stub begin ===") { $in = $true; continue }
        if ($l -eq "# === MHWilds offline stub end ===") { break }
        if ($in -and $l -match '^\s*([0-9a-fA-F\.:]+)\s+\S') { $ips += $Matches[1] }
    }
    return @($ips | Select-Object -Unique)
}

function Test-HostsValid {
    $ips = @(Get-HostsBlockIPs)
    if ($ips.Count -eq 0) { return $false }
    return (-not ($ips | Where-Object { $_ -in @("0.0.0.0", "::") }))
}

$script:KitPythonExe = $null
function Test-PythonCandidate {
    param([string]$Exe)
    if (-not $Exe -or -not (Test-Path -LiteralPath $Exe)) { return $null }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = (& $Exe -c "import sys;print('__PY__'+str(sys.version_info[0]*100+sys.version_info[1])+'|'+sys.executable)" 2>$null | Out-String)
    } catch { $out = "" } finally { $ErrorActionPreference = $prev }
    if ($out -match "__PY__(\d+)\|(.+)") {
        if ([int]$Matches[1] -ge 309) { return $Matches[2].Trim() }
    }
    return $null
}
function Get-PythonExe {
    if ($script:KitPythonExe) { return $script:KitPythonExe }
    $root = (Get-KitPaths).Root
    $cand = Join-Path $root "_runtime\python\python.exe"
    if (Test-Path -LiteralPath $cand) { $script:KitPythonExe = $cand; return $cand }
    $list = New-Object System.Collections.Generic.List[string]
    $onPath = @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $onPath | Where-Object { $_ -notlike "*\WindowsApps\*" } | ForEach-Object { $list.Add($_) }
    $pyl = Get-Command py -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pyl) {
        $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
        try { $e = (& $pyl.Source -3 -c "import sys;print(sys.executable)" 2>$null | Select-Object -First 1) } catch { $e = $null } finally { $ErrorActionPreference = $prev }
        if ($e) { $list.Add(([string]$e).Trim()) }
    }
    foreach ($base in @((Join-Path $env:LOCALAPPDATA "Programs\Python"), $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if (-not $base -or -not (Test-Path -LiteralPath $base)) { continue }
        Get-ChildItem -LiteralPath $base -Directory -Filter "Python3*" -ErrorAction SilentlyContinue |
            Sort-Object { [int](($_.Name -replace '\D', '') + '0') } -Descending |
            ForEach-Object { $list.Add((Join-Path $_.FullName "python.exe")) }
    }
    $onPath | Where-Object { $_ -like "*\WindowsApps\*" } | ForEach-Object { $list.Add($_) }
    foreach ($c in $list) {
        $ok = Test-PythonCandidate $c
        if ($ok) { $script:KitPythonExe = $ok; return $ok }
    }
    return $null
}

function Test-PythonImport {
    param([string]$Code)
    $exe = Get-PythonExe
    if (-not $exe) { return $false }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $exe -c ($Code + ";print('__PYOK__')") 2>$null
        return (($out | Out-String) -match "__PYOK__")
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Get-CaFileThumbprint {
    $f = Join-Path (Get-KitPaths).Certs "ca\rootCA.crt"
    if (-not (Test-Path $f)) { return $null }
    try { return (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($f)).Thumbprint } catch { return $null }
}

function Get-InstalledCaThumbprints {
    try {
        $s = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
        $s.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadOnly)
        $t = @($s.Certificates | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" } | ForEach-Object { $_.Thumbprint })
        $s.Close()
        return $t
    } catch {
        return @()
    }
}

function Test-CaInstalled {
    $installed = @(Get-InstalledCaThumbprints)
    $mine = Get-CaFileThumbprint
    if (-not $mine) { return ($installed.Count -gt 0) }
    return ($installed -contains $mine)
}

function Test-GameRunning {
    return [bool](Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue)
}

function Get-HostsSessionFiles {
    $logs = (Get-KitPaths).Logs
    return @{ Pid = (Join-Path $logs "hosts_session.pid"); Stop = (Join-Path $logs "hosts_session.stop"); Log = (Join-Path $logs "hosts_session.log") }
}

function Get-HostsSessionPid {
    $f = Get-HostsSessionFiles
    if (-not (Test-Path -LiteralPath $f.Pid)) { return $null }
    $n = 0
    if (-not [int]::TryParse(([System.IO.File]::ReadAllText($f.Pid)).Trim(), [ref]$n)) { return $null }
    $p = Get-Process -Id $n -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -eq "powershell") { return $n }
    return $null
}

function Start-HostsSession([string]$Game = "") {
    $f = Get-HostsSessionFiles
    $old = Get-HostsSessionPid
    if ($old -and (Test-HostsConfigured) -and (Test-HostsValid)) {
        Write-Ok ("hosts active (helper PID " + $old + ")")
        return $true
    }
    if ($old) { [void](Stop-HostsSession -Quiet) }
    New-Item -ItemType Directory -Force -Path (Split-Path $f.Pid -Parent) | Out-Null
    Remove-Item -LiteralPath $f.Stop -Force -ErrorAction SilentlyContinue

    $hs = Join-Path (Get-KitPaths).Tools "hosts_session.ps1"
    if (-not (Test-Path $hs)) { Write-Err2 ("File not found: " + $hs); return $false }
    Write-Info "Applying hosts: click 'Yes' when the administrator prompt appears (it is undone automatically when you close the game)"
    try {
        Start-Process powershell -Verb RunAs -WindowStyle Hidden -ErrorAction Stop `
            -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',"`"$hs`"",'-BetaExe',"`"$(if ($Game) { [IO.Path]::Combine($Game, 'MonsterHunterWilds.exe') })`"" | Out-Null
    } catch {
        Write-Err2 ("The administrator prompt was declined. Without hosts the game cannot connect (R1152): " + $_.Exception.Message)
        return $false
    }
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        if ((Test-HostsConfigured) -and (Test-HostsValid)) {
            Write-Ok "hosts applied (undone automatically when you close the game)"
            return $true
        }
    }
    Write-Err2 "hosts was not applied. Turn off your antivirus' hosts protection and try again"
    Write-Info ("  Log: " + $f.Log)
    return $false
}

function Stop-HostsSession([switch]$Quiet) {
    $f = Get-HostsSessionFiles
    $sp = Get-HostsSessionPid
    if ($sp) {
        [System.IO.File]::WriteAllText($f.Stop, "stop")
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            if (-not (Get-HostsSessionPid)) { break }
        }
    }
    if (-not (Test-HostsConfigured)) {
        if (-not $Quiet) { Write-Ok "hosts restored (the main game can reach the real servers)" }
        return $true
    }
    $hs = Join-Path (Get-KitPaths).Tools "uninstall_hosts.ps1"
    if (-not $Quiet) { Write-Info "Removing hosts: click 'Yes' when the administrator prompt appears" }
    Remove-Item -LiteralPath (Get-HostsWriteErrorFile) -Force -ErrorAction SilentlyContinue
    try {
        Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ErrorAction Stop `
            -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" | Out-Null
    } catch {
        if (-not $Quiet) { Write-Err2 ("The administrator prompt was declined: " + $_.Exception.Message) }
        return $false
    }
    Start-Sleep -Milliseconds 500
    if (Test-HostsConfigured) {
        if (-not $Quiet) { Write-HostsStuckHelp }
        return $false
    }
    if (-not $Quiet) { Write-Ok "hosts restored (the main game can reach the real servers)" }
    return $true
}

function Get-HostsWriteErrorFile { return (Join-Path (Get-KitPaths).Logs "hosts_write_error.txt") }

function Write-HostsStuckHelp {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    $ef = Get-HostsWriteErrorFile
    Write-Err2 "Could not remove the hosts entries (the main game gets R1152 while they stay)"
    if (Test-Path -LiteralPath $ef) {
        Write-Info ("  Reason: " + ([System.IO.File]::ReadAllText($ef)).Trim())
    }
    Write-Info "  1) Turn off your antivirus' hosts protection for a moment and run [3] again"
    Write-Info "  2) If it is still there, run Notepad 'as administrator', open the file below,"
    Write-Info ("     " + $h)
    Write-Info "     delete the lines from '# === MHWilds offline stub begin ===' to '... end ===' and save"
}

$BETA_APPID = "3065170"

function Get-LaunchPref {
    $f = Join-Path (Get-KitPaths).Core "launch_mode.txt"
    if (Test-Path -LiteralPath $f) {
        $v = ([System.IO.File]::ReadAllText($f)).Trim().ToLower()
        if ($v -eq "steam") { return "steam" }
        if ($v -eq "shortcut") { return "shortcut" }
    }
    return "direct"
}

function Set-LaunchPref([string]$mode) {
    $f = Join-Path (Get-KitPaths).Core "launch_mode.txt"
    [System.IO.File]::WriteAllText($f, $mode)
}

function Get-GamePatchMode([string]$game) {
    $exe = Get-PythonExe
    $patch = Join-Path (Get-KitPaths).Tools "patch_exe.py"
    if (-not $exe -or -not $game -or -not (Test-Path $patch)) { return $null }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $exe $patch --game $game --mode 2>$null | Out-String
        $w = $out.Trim()
        if ($w -in @("patched", "original", "partial", "unknown", "missing")) { return $w }
        return $null
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Find-GameShortcut([string]$game) {
    $py = Get-PythonExe
    $tool = Join-Path (Get-KitPaths).Tools "steam_shortcut.py"
    if (-not $py -or -not $game -or -not (Test-Path -LiteralPath $tool)) { return $null }
    $steam = $null; $acc = ""
    try { $steam = (Get-ItemProperty "HKCU:\Software\Valve\Steam" -ErrorAction Stop).SteamPath } catch { }
    if (-not $steam) { return $null }
    try { $au = (Get-ItemProperty "HKCU:\Software\Valve\Steam\ActiveProcess" -ErrorAction Stop).ActiveUser; if ($au) { $acc = [string]$au } } catch { }
    $exe = [IO.Path]::Combine($game, "MonsterHunterWilds.exe")
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $pyArgs = @($tool, "--steam-root", $steam, "--exe", $exe)
        if ($acc -and $acc -ne "0") { $pyArgs += @("--account", $acc) }
        $out = (& $py @pyArgs 2>$null | Out-String).Trim()
        $j = $out | ConvertFrom-Json
        if ($j.found) { return @{ GameId = [string]$j.gameid; Name = [string]$j.name; Account = [string]$j.account } }
    } catch { } finally { $ErrorActionPreference = $prev }
    return $null
}

$KIT_SHORTCUT_NAME = "MonsterHunterWilds (Offline Kit)"

function Invoke-GameShortcutChange([string]$game, [switch]$Remove) {
    if (Test-GameRunning) { Write-Err2 ("The game is running, so the Steam shortcut is not changed. Close the game and try again."); return $false }
    $py = Get-PythonExe
    $tool = Join-Path (Get-KitPaths).Tools "steam_shortcut.py"
    if (-not $py) { Write-Err2 ("No Python. Run [1] Install first"); return $false }
    $reg = $null; try { $reg = Get-ItemProperty "HKCU:\Software\Valve\Steam" -ErrorAction Stop } catch { }
    if (-not $reg -or -not $reg.SteamPath) { Write-Err2 ("Could not find the Steam install folder"); return $false }
    $steamRoot = [string]$reg.SteamPath
    $steamExe = if ($reg.SteamExe) { [string]$reg.SteamExe } else { Join-Path $steamRoot "steam.exe" }
    $acc = ""
    try { $au = (Get-ItemProperty "HKCU:\Software\Valve\Steam\ActiveProcess" -ErrorAction Stop).ActiveUser; if ($au -and [int64]$au -gt 0) { $acc = [string]$au } } catch { }
    if (-not $acc) {
        $dirs = @(Get-ChildItem -LiteralPath (Join-Path $steamRoot "userdata") -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\d+$' -and $_.Name -ne "0" })
        if ($dirs.Count -eq 1) { $acc = $dirs[0].Name }
    }
    if (-not $acc) { Write-Err2 ("Cannot tell which Steam account to use. Start Steam, log in, then try again."); return $false }

    $wasRunning = [bool](Get-Process -Name steam -ErrorAction SilentlyContinue)
    if ($wasRunning) {
        Write-Info "Closing Steam for a moment (Steam would overwrite the shortcut file while running) ..."
        try { Start-Process -FilePath $steamExe -ArgumentList "-shutdown" -ErrorAction Stop } catch { }
        $t0 = Get-Date
        while ((Get-Process -Name steam -ErrorAction SilentlyContinue) -and ((Get-Date) - $t0).TotalSeconds -lt 60) { Start-Sleep -Milliseconds 500 }
        if (Get-Process -Name steam -ErrorAction SilentlyContinue) {
            Write-Err2 "Steam did not close, stopping (nothing changed). Exit Steam yourself and try again."
            return $false
        }
        Start-Sleep -Seconds 2
    }
    $exe = [IO.Path]::Combine($game, "MonsterHunterWilds.exe")
    $mode = if ($Remove) { "--remove" } else { "--add" }
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $out = (& $py $tool --steam-root $steamRoot --exe $exe --account $acc $mode 2>$null | Out-String).Trim()
    $ErrorActionPreference = $prev
    $r = $null; try { $r = $out | ConvertFrom-Json } catch { }
    $ok = ($r -and $r.ok)
    if ($ok -and $r.changed) {
        if ($Remove) { Write-Ok "Removed the kit shortcut from Steam" }
        else { Write-Ok ("Added a shortcut to Steam: " + $KIT_SHORTCUT_NAME) }
    } elseif ($ok) {
        Write-Info "Nothing to change (already done)"
    } else {
        $why = if (-not $r) { $out } else { switch ([string]$r.error) {
            "game"    { "the game is running" }
            "steam"   { "Steam is still running" }
            "account" { "Steam account folder not found" }
            "verify"  { "could not verify the result (left as it was)" }
            default   { [string]$r.error } } }
        Write-Err2 ("Could not change the Steam shortcut (nothing changed): " + $why)
    }
    if ($wasRunning) {
        Write-Info "Starting Steam again"
        try { Start-Process -FilePath $steamExe -ErrorAction Stop } catch { Write-Warn2 "Please start Steam yourself" }
    }
    return [bool]$ok
}

function Write-ShortcutHowTo([string]$game) {
    Write-Info "  Add the game to Steam once as a 'Non-Steam Game':"
    Write-Info "    1) Steam, bottom left: '+ Add a Game' -> 'Add a Non-Steam Game...'"
    Write-Info "    2) 'Browse' -> pick the file below -> 'Add Selected Programs'"
    Write-Info ("       " + [IO.Path]::Combine($game, "MonsterHunterWilds.exe"))
    Write-Info "    3) After adding it, fully quit and restart Steam to be sure (Steam then saves the shortcut)"
    Write-Info "  Gamepad settings: Library -> that shortcut -> gear icon -> Controller settings."
}

function Get-SteamInputFixPayload { Join-Path (Get-KitPaths).Core "steam_input_fix\winmm.dll" }

function Test-KitWinmm([string]$path) {
    try { return ([System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($path))).Contains("steam_input_fix.log") } catch { return $false }
}

function Get-SteamInputFixState([string]$game) {
    $dll = Join-Path $game "winmm.dll"
    if (-not (Test-Path -LiteralPath $dll)) { return "none" }
    if (-not (Test-KitWinmm $dll)) { return "other" }
    $payload = Get-SteamInputFixPayload
    if ((Test-Path -LiteralPath $payload) -and ((Get-FileHash -LiteralPath $dll).Hash -eq (Get-FileHash -LiteralPath $payload).Hash)) { return "installed" }
    return "outdated"
}

function Install-SteamInputFix([string]$game, [switch]$Quiet) {
    if (-not $game) { return $false }
    $payload = Get-SteamInputFixPayload
    if (-not (Test-Path -LiteralPath $payload)) { if (-not $Quiet) { Write-Warn2 ("File not found: " + $payload) }; return $false }
    $state = Get-SteamInputFixState $game
    if ($state -eq "installed") { if (-not $Quiet) { Write-Ok "Gamepad fix: already applied" }; return $true }
    if ($state -eq "other") {
        if (-not $Quiet) { Write-Warn2 "Another mod's winmm.dll is in the game folder, skipping the gamepad fix" }
        return $false
    }
    if (Test-GameRunning) { if (-not $Quiet) { Write-Warn2 "The game is running, skipping the gamepad fix" }; return $false }
    try { Copy-Item -LiteralPath $payload -Destination (Join-Path $game "winmm.dll") -Force -ErrorAction Stop } catch {
        if (-not $Quiet) { Write-Err2 ("Gamepad fix failed: " + $_.Exception.Message) }
        return $false
    }
    if (-not $Quiet) { Write-Ok "Gamepad fix applied (pads work even without the main game installed)" }
    return $true
}

function Uninstall-SteamInputFix([string]$game, [switch]$Quiet) {
    if (-not $game) { return $false }
    $state = Get-SteamInputFixState $game
    if ($state -notin @("installed", "outdated")) { return $true }
    if (Test-GameRunning) { if (-not $Quiet) { Write-Warn2 "The game is running, could not undo the gamepad fix" }; return $false }
    try {
        Remove-Item -LiteralPath (Join-Path $game "winmm.dll") -Force -ErrorAction Stop
        Remove-Item -LiteralPath (Join-Path $game "steam_input_fix.log") -Force -ErrorAction SilentlyContinue
    } catch {
        if (-not $Quiet) { Write-Err2 ("Undoing the gamepad fix failed: " + $_.Exception.Message) }
        return $false
    }
    if (-not $Quiet) { Write-Ok "Gamepad fix undone (winmm.dll removed)" }
    return $true
}

function Start-GameByPref([string]$game) {
    $pref = Get-LaunchPref
    if ($pref -eq "steam") {
        Start-Process ("steam://rungameid/" + $BETA_APPID) | Out-Null
    } elseif ($pref -eq "shortcut" -and ($sc = Find-GameShortcut $game)) {
        Start-Process ("steam://rungameid/" + $sc.GameId) | Out-Null
    } else {
        if ($pref -eq "shortcut") {
            Write-Warn2 "Could not find the game shortcut in Steam, so the exe is started directly (no gamepad translation)."
            Write-ShortcutHowTo $game
        }
        $exe = Join-Path $game "MonsterHunterWilds.exe"
        Start-Process -FilePath $exe -WorkingDirectory $game | Out-Null
    }
}

# The name of the kit from NAME.txt: TITLE, SHORT or FILE
function Get-KitName([string]$Key = "SHORT") {
    $f = Join-Path (Get-KitPaths).Root "NAME.txt"
    if ((Test-Path -LiteralPath $f) -and [System.IO.File]::ReadAllText($f) -match ("(?m)^" + $Key + "=([^\r\n]+)")) { return $Matches[1].Trim() }
    return "Offline-kit"
}

function Get-KitVersion {
    $f = Join-Path (Get-KitPaths).Root "VERSION"
    if (Test-Path -LiteralPath $f) { return ([System.IO.File]::ReadAllText($f)).Trim() }
    return "0.0.0"
}

function Invoke-KitCleanup {
    $root = (Get-KitPaths).Root
    $list = Join-Path $root "_b\removed_files.txt"
    if (-not (Test-Path -LiteralPath $list)) { return }
    foreach ($line in [System.IO.File]::ReadAllLines($list)) {
        $rel = $line.Trim()
        if (-not $rel -or $rel.StartsWith("#") -or $rel.Contains("..") -or [System.IO.Path]::IsPathRooted($rel)) { continue }
        $old = Join-Path $root $rel
        if (Test-Path -LiteralPath $old -PathType Leaf) {
            Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue
            if (-not (Test-Path -LiteralPath $old)) { Write-Info ("Cleaned up old files: " + $rel) }
            $dir = Split-Path -Parent $old
            if ($dir -and ($dir.TrimEnd('\') -ne $root.TrimEnd('\')) -and (Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
                Remove-Item -LiteralPath $dir -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

function Write-Head([string]$text) {
    Write-Host ""
    Write-Host ("=== " + $text + " ===") -ForegroundColor Cyan
}

function Write-Ok([string]$text)   { Write-Host ("  [OK]   " + $text) -ForegroundColor Green }
function Write-Warn2([string]$text){ Write-Host ("  [WARN] " + $text) -ForegroundColor Yellow }
function Write-Err2([string]$text) { Write-Host ("  [FAIL] " + $text) -ForegroundColor Red }
function Write-Info([string]$text) { Write-Host ("  " + $text) }
