# Collect crash logs: packs the logs and dumps of the crashed run into one ZIP on the Desktop. Nothing is sent.
# User and PC names in text files are replaced with <USER> and <PC>. Test arguments: -GameDir -OutDir -NoExplorer
param(
    [string]$GameDir,
    [string]$OutDir,
    [switch]$NoExplorer
)

. (Join-Path $PSScriptRoot "common.ps1")
$ErrorActionPreference = "Stop"
$P = Get-KitPaths
if (-not $OutDir) { $OutDir = [Environment]::GetFolderPath("Desktop") }
if (-not $GameDir) { $GameDir = Get-GameDir }
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function Get-FreeName([string]$dir, [string]$stem) {
    $p = Join-Path $dir ($stem + ".zip"); $n = 2
    while (Test-Path -LiteralPath $p) { $p = Join-Path $dir ($stem + "-" + $n + ".zip"); $n++ }
    return $p
}

function Hide-Personal([string]$text) {
    $text = [regex]::Replace($text, '(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/\r\n"''<>|]+', '${1}<USER>')
    foreach ($name in @($env:USERNAME, $env:COMPUTERNAME)) {
        if ($name -and $name.Length -ge 3) {
            $tag = if ($name -eq $env:COMPUTERNAME) { "<PC>" } else { "<USER>" }
            $text = [regex]::Replace($text, '(?i)(?<![A-Za-z0-9])' + [regex]::Escape($name) + '(?![A-Za-z0-9])', $tag)
        }
    }
    return $text
}

function Copy-Text([string]$src, [string]$dst) {
    $raw = [IO.File]::ReadAllBytes($src)
    $text = [Text.Encoding]::UTF8.GetString($raw)
    [IO.File]::WriteAllText($dst, (Hide-Personal $text), $Utf8)
}

function Get-CrashLog([string]$game) {
    foreach ($n in @("re2_framework_log.txt", "re2_framework_log.prev.txt")) {
        $f = Join-Path $game $n
        if ((Test-Path -LiteralPath $f) -and (Select-String -LiteralPath $f -SimpleMatch "Exception occurred" -Quiet)) { return $f }
    }
    return $null
}

function Get-LineTime([string]$l) {
    if ($l -notmatch '^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)') { return $null }
    $t = [datetime]::MinValue
    if ([datetime]::TryParseExact($Matches[1], "yyyy-MM-dd HH:mm:ss", [Globalization.CultureInfo]::InvariantCulture,
                                  [Globalization.DateTimeStyles]::None, [ref]$t)) { return $t }
    return $null
}

$ExceptionNames = @{ "c0000005" = "access violation"; "80000003" = "breakpoint"; "c0000409" = "fail fast";
                     "c00000fd" = "stack overflow"; "c0000374" = "heap corruption"; "e06d7363" = "C++ exception";
                     "c000001d" = "illegal instruction"; "c0000094" = "divide by zero" }

function Get-StackFrames([string[]]$lines, [int]$from) {
    $frames = New-Object System.Collections.Generic.List[object]
    $in = $false; $name = $null
    for ($j = $from; $j -lt $lines.Count; $j++) {
        $l = $lines[$j]
        if (-not $in) { if ($l -match '\] Call stack:') { $in = $true }; continue }
        if ($l -match '^\s+(\S.*?) \+ 0x([0-9a-fA-F]+)\s*$') {
            $frames.Add(@{ Name = $name; Module = [IO.Path]::GetFileName($Matches[1].Trim()); Off = $Matches[2].ToLower() })
            $name = $null
        } elseif ($l -match '^ (\S.*)$') { $name = $Matches[1].Trim() }
        elseif ($l.StartsWith("[") -and $frames.Count -gt 0) { break }
    }
    return ,$frames
}

function Get-OutsideCrash([string[]]$lines, [int]$at, [string]$code, $rip, $time) {
    $kind = $ExceptionNames[$code]
    if (-not $kind) { $kind = "exception " + $code }
    $frames = Get-StackFrames $lines $at
    $k = -1
    for ($j = 0; $j -lt $frames.Count; $j++) { if ($frames[$j].Name -eq "KiUserExceptionDispatcher") { $k = $j } }
    $fault = $null; $gf = $null
    if ($k + 1 -lt $frames.Count) { $fault = $frames[$k + 1] }
    for ($j = $k + 1; $j -lt $frames.Count; $j++) { if ($frames[$j].Module -eq "MonsterHunterWilds.exe") { $gf = $frames[$j]; break } }
    $where = "?"
    if ($fault) { $where = $fault.Module + "+0x" + $fault.Off }
    elseif ($rip -ne $null) {
        for ($j = $at; $j -lt $lines.Count; $j++) {
            if ($lines[$j] -match '\] Module:\s*([0-9a-fA-F]+)\s+(.+)$') {
                $mb = [Convert]::ToInt64($Matches[1], 16)
                if ($rip -ge $mb) { $where = [IO.Path]::GetFileName($Matches[2].Trim()) + "+0x" + ($rip - $mb).ToString("x") }
                break
            }
        }
    }
    if ($code -eq "80000003" -and $fault -and $fault.Name -eq "DebugBreak" -and $gf) {
        $last = 0
        if ($time) {
            for ($j = $at - 1; $j -ge 0; $j--) {
                $t = Get-LineTime $lines[$j]
                if ($t -eq $null) { continue }
                if (($time - $t).TotalSeconds -gt 90) { break }
                if ($lines[$j] -match 'Last chance encountered for hooking') { $last++ }
            }
        }
        $pre = if ($last -ge 2) { "hang: watchdog DebugBreak at " } else { "DebugBreak at " }
        return $pre + "MonsterHunterWilds.exe+0x" + $gf.Off
    }
    $s = $kind + " at " + $where
    if ($gf) { $s += ", game MonsterHunterWilds.exe+0x" + $gf.Off }
    return $s
}

function Get-CrashInfo([string]$game, [string]$log) {
    $info = @{ Crash = "?"; Mission = "?"; Monster = "?"; Time = $null }
    if (-not $log) { return $info }
    $lines = [IO.File]::ReadAllLines($log)
    $base = $null; $size = $null; $rip = $null; $mission = $null; $code = $null; $at = -1
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $l = $lines[$i]
        if ($l -match 'Game Module Addr:\s*([0-9a-fA-F]+)') { $base = [Convert]::ToInt64($Matches[1], 16) }
        elseif ($l -match 'Game Module Size:\s*([0-9a-fA-F]+)') { $size = [Convert]::ToInt64($Matches[1], 16) }
        elseif ($l -match '\[SizeSeed\] mission (\d+)') { $mission = $Matches[1] }
        elseif ($l -match 'Exception occurred:\s*([0-9a-fA-F]+)') { $code = $Matches[1].ToLower(); $info.Time = Get-LineTime $l }
        elseif ($l -match 'RIP \(exception record\):\s*([0-9a-fA-F]+)') { $rip = [Convert]::ToInt64($Matches[1], 16); $at = $i; break }
    }
    if ($rip -ne $null -and $base -ne $null -and $size -ne $null -and $rip -ge $base -and $rip -lt ($base + $size)) {
        $info.Crash = "MonsterHunterWilds.exe+0x" + ($rip - $base).ToString("x")
    } elseif ($at -ge 0) {
        try { $info.Crash = Get-OutsideCrash $lines $at $code $rip $info.Time } catch { }
    }
    if ($mission) {
        $info.Mission = $mission
        $qdir = Join-Path $game "reframework\data\offline_lab_quests"
        foreach ($q in @(Get-ChildItem -LiteralPath $qdir -Filter *.json -ErrorAction SilentlyContinue)) {
            try {
                $j = [IO.File]::ReadAllText($q.FullName) | ConvertFrom-Json
                if (@($j.missions) -contains [int]$mission) { $info.Monster = $q.BaseName; break }
            } catch { }
        }
    }
    return $info
}

function Get-ShaderLine([string]$game) {
    $pk = Join-Path (Split-Path $P.Tools -Parent) "content\retail_shaders.json"
    if (-not (Test-Path -LiteralPath $pk)) { return "retail shaders: no pack in this kit" }
    try { $files = @(([IO.File]::ReadAllText($pk) | ConvertFrom-Json).files) } catch { return "retail shaders: ?" }
    $sha = [Security.Cryptography.SHA256]::Create()
    $ok = 0
    foreach ($it in $files) {
        $path = Join-Path $game ($it.path -replace '/', '\')
        if (-not (Test-Path -LiteralPath $path)) { continue }
        $s = [IO.File]::OpenRead($path)
        try { $h = -join ($sha.ComputeHash($s) | ForEach-Object { $_.ToString("x2") }) } finally { $s.Dispose() }
        if ($h -eq $it.sha) { $ok++ }
    }
    return ("retail shaders: " + $ok + "/" + $files.Count)
}

function Get-ContentSummary([string]$game) {
    $f = Join-Path $game "_offline_lab_content\installed.json"
    if (-not (Test-Path -LiteralPath $f)) { return @("content: not installed") }
    $rec = [IO.File]::ReadAllText($f) | ConvertFrom-Json
    $ok = 0; $bad = New-Object System.Collections.Generic.List[string]; $miss = New-Object System.Collections.Generic.List[string]
    $sha = [Security.Cryptography.SHA256]::Create()
    $names = @($rec.PSObject.Properties.Name)
    $i = 0
    foreach ($rel in $names) {
        $i++
        if ($i % 1000 -eq 0) { Write-Host ("    " + "Checking installed files " + $i + "/" + $names.Count) -ForegroundColor DarkGray }
        $want = $rec.$rel.sha
        $path = Join-Path $game ($rel -replace '/', '\')
        if (-not (Test-Path -LiteralPath $path)) { $miss.Add($rel); continue }
        $s = [IO.File]::OpenRead($path)
        try { $h = -join ($sha.ComputeHash($s) | ForEach-Object { $_.ToString("x2") }) } finally { $s.Dispose() }
        if ($h -eq $want) { $ok++ } else { $bad.Add($rel) }
    }
    $out = @("content: files " + $names.Count + " ok " + $ok + " changed " + $bad.Count + " missing " + $miss.Count)
    foreach ($r in ($bad | Select-Object -First 20)) { $out += "  changed " + $r }
    foreach ($r in ($miss | Select-Object -First 20)) { $out += "  missing " + $r }
    return $out
}

function Get-SystemLines {
    $out = @()
    try {
        $os = Get-CimInstance Win32_OperatingSystem
        $out += "windows: " + $os.Caption + " " + $os.Version + " (build " + $os.BuildNumber + ")"
    } catch { $out += "windows: " + [Environment]::OSVersion.VersionString }
    try {
        $g = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + " / driver " + $_.DriverVersion })
        $out += "gpu: " + ($g -join "; ")
    } catch { $out += "gpu: ?" }
    return $out
}

function Get-FolderTime($d) {
    $t = [datetime]::MinValue
    if ([datetime]::TryParseExact($d.Name, "yyyy_MMdd_HHmm", [Globalization.CultureInfo]::InvariantCulture,
                                  [Globalization.DateTimeStyles]::None, [ref]$t)) { return $t }
    return $d.LastWriteTime
}

function Get-CrashReportDir([string]$game, $time) {
    $cr = Join-Path $game "CrashReport"
    if (-not (Test-Path -LiteralPath $cr)) { return $null }
    $dirs = @(Get-ChildItem -LiteralPath $cr -Directory -ErrorAction SilentlyContinue)
    if ($dirs.Count -eq 0) { return $null }
    if (-not $time) {
        $dmp = Join-Path $game "reframework_crash.dmp"
        if (Test-Path -LiteralPath $dmp) { $time = (Get-Item -LiteralPath $dmp).LastWriteTime }
    }
    if ($time) {
        $best = $null; $gap = 11.0
        foreach ($d in $dirs) {
            $g = [Math]::Abs(((Get-FolderTime $d) - $time).TotalMinutes)
            if ($g -le 10 -and $g -lt $gap) { $best = $d; $gap = $g }
        }
        return $best
    }
    $start = $null
    foreach ($n in @("re2_framework_log.prev.txt", "re2_framework_log.txt")) {
        $f = Join-Path $game $n
        if (-not (Test-Path -LiteralPath $f)) { continue }
        foreach ($l in @(Get-Content -LiteralPath $f -TotalCount 20 -Encoding UTF8)) { $start = Get-LineTime $l; if ($start) { break } }
        if ($start) { break }
    }
    $newest = $dirs | Sort-Object { Get-FolderTime $_ } -Descending | Select-Object -First 1
    if ($start -and (Get-FolderTime $newest) -lt $start.AddMinutes(-1)) { return $null }
    return $newest
}

function New-CrashZip([string]$game, [string]$Dir, [switch]$NoDumps) {
    if (-not $Dir) { $Dir = $OutDir }
    $zip = Get-FreeName $Dir ("mhwilds-crash-" + (Get-Date -Format "yyyyMMdd-HHmm"))
    $stage = Join-Path ([IO.Path]::GetTempPath()) ("mhwilds-crash-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    try {
        $log = Get-CrashLog $game
        foreach ($nm in @("re2_framework_log.txt", "re2_framework_log.prev.txt")) {
            $f = Join-Path $game $nm
            if (Test-Path -LiteralPath $f) { Copy-Text $f (Join-Path $stage $nm) }
        }
        $dmp = Join-Path $game "reframework_crash.dmp"
        if (-not $NoDumps -and (Test-Path -LiteralPath $dmp)) { Copy-Item -LiteralPath $dmp -Destination $stage }
        $info = Get-CrashInfo $game $log
        $newest = Get-CrashReportDir $game $info.Time
        $crNote = "none"
        if ($newest) {
            $crNote = $newest.Name
            $t = Join-Path $newest.FullName "CrashReport.txt"
            if (Test-Path -LiteralPath $t) { Copy-Text $t (Join-Path $stage "CrashReport.txt") }
            $m = Join-Path $newest.FullName "MiniDump.dmp"
            if (-not $NoDumps -and (Test-Path -LiteralPath $m) -and (Get-Item -LiteralPath $m).Length -gt 0) { Copy-Item -LiteralPath $m -Destination $stage }
        } else {
            $cr = Join-Path $game "CrashReport"
            $old = @(Get-ChildItem -LiteralPath $cr -Directory -ErrorAction SilentlyContinue) | Sort-Object { Get-FolderTime $_ } -Descending | Select-Object -First 1
            if ($old) { $crNote = "none (newest " + $old.Name + " is not from this crash)" }
        }
        $state = Join-Path $game "_offline_lab_content"
        foreach ($nm in @("installed.json", "options.json")) {
            $f = Join-Path $state $nm
            if (Test-Path -LiteralPath $f) { Copy-Text $f (Join-Path $stage $nm) }
        }
        $fix = "not installed"
        if (Test-Path -LiteralPath (Join-Path $game "reframework\plugins\offline_lab_f62.dll")) { $fix = "installed, no line in the crash log" }
        if ($log) {
            $hit = Select-String -LiteralPath $log -Pattern '\[OfflineLabF62\] (result=.*)$' -Encoding UTF8 | Select-Object -Last 1
            if ($hit) { $fix = $hit.Matches[0].Groups[1].Value.Trim() }
        }
        $opt = "?"
        try { $opt = (@(([IO.File]::ReadAllText((Join-Path $state "options.json")) | ConvertFrom-Json).optional) -join ",") } catch { }
        if (-not $opt) { $opt = "none" }
        # each item in parentheses: "," binds tighter than "+" and would join the strings into one line
        $sum = @(
            ("kit: " + (Get-KitVersion)),
            ("collected: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")),
            ("crash: " + $info.Crash),
            ("mission: " + $info.Mission),
            ("monster: " + $info.Monster),
            ("crash log: " + $(if ($log) { Split-Path $log -Leaf } else { "none" })),
            ("crash report: " + $crNote),
            ("optional packs: " + $opt),
            ("texture close fix: " + $fix),
            (Get-ShaderLine $game)
        ) + @(Get-SystemLines) + @(Get-ContentSummary $game)
        [IO.File]::WriteAllText((Join-Path $stage "summary.txt"), (Hide-Personal (($sum -join "`r`n") + "`r`n")), $Utf8)
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::CreateFromDirectory($stage, $zip, [IO.Compression.CompressionLevel]::Optimal, $false)
        return @{ Zip = $zip; Info = $info; Files = @(Get-ChildItem -LiteralPath $stage -File | Sort-Object Name) }
    } finally {
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Show-Manual([string]$zip) {
    Write-Host ""
    Write-Host ("  " + "Nothing was sent. Crash dumps can contain personal data, so do not post this ZIP publicly: " + $zip) -ForegroundColor Yellow
    if (-not $NoExplorer) { Start-Process explorer.exe -ArgumentList ('/select,"' + $zip + '"') }
}

function Invoke-Collect([string]$game) {
    Write-Head "Collect crash logs"
    if (-not $game) {
        Write-Err2 "Game folder unknown. Run [1] Install first."
        return
    }
    $r = New-CrashZip $game
    Write-Info ("Created: " + $r.Zip)
    foreach ($f in $r.Files) { Write-Info ("  " + $f.Name + "  " + [math]::Ceiling($f.Length / 1KB) + " KB") }
    Write-Info ("Crash: " + $r.Info.Crash + "   " + "Quest: " + $r.Info.Mission + "   " + "Monster: " + $r.Info.Monster)
    Write-Info "User names in text files were replaced with <USER>. Dump files (.dmp) are as they are."
    Show-Manual $r.Zip
}
Invoke-Collect $GameDir
