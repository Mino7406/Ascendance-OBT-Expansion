# Keeps the hosts lines only while the game runs (as administrator, without a window).
#   1) install_hosts.ps1  2) waits for the game to start and to close  3) uninstall_hosts.ps1
# The beta and the main game use the same domains, so the main game could not go online (R1152) while the lines are there.
# Ends at once when _b\logs\hosts_session.stop appears (menu [3] and [7] make it), or when the main game is started.
# If the PC is switched off in between, the lines stay: menu [3] removes them.
param(
    [int]$AppearTimeout = 300,
    [int]$Grace = 20,
    [string]$BetaExe = ""
)

$ErrorActionPreference = "Continue"

$logs     = Join-Path (Split-Path $PSScriptRoot -Parent) "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$logFile  = Join-Path $logs "hosts_session.log"
$pidFile  = Join-Path $logs "hosts_session.pid"
$stopFile = Join-Path $logs "hosts_session.stop"

function Write-Log([string]$msg) {
    $line = (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "  " + $msg
    try { Add-Content -Path $logFile -Value $line -Encoding UTF8 } catch { }
}
function Invoke-Tool([string]$name) {
    $path = Join-Path $PSScriptRoot $name
    try {
        & $path *>&1 | ForEach-Object { Write-Log ("    " + $_) }
    } catch {
        Write-Log ("    " + $name + " error: " + $_.Exception.Message)
    }
}
function Get-NormPath([string]$p) {
    if (-not $p) { return "" }
    try { return [IO.Path]::GetFullPath($p.Trim().Trim('"')).TrimEnd('\').ToLowerInvariant() } catch { return $p.ToLowerInvariant() }
}
$script:BetaExeNorm = Get-NormPath $BetaExe

function Test-MainWildsExe([string]$exePath) {
    if (-not $exePath) { return $false }
    if ((Get-NormPath $exePath) -eq $script:BetaExeNorm) { return $false }
    if ([IO.Path]::GetFileName($exePath) -ne "MonsterHunterWilds.exe") { return $false }
    try {
        $dir = Split-Path $exePath -Parent                 # ...\steamapps\common\<installdir>
        $common = Split-Path $dir -Parent
        $steamapps = Split-Path $common -Parent
        if ((Split-Path $common -Leaf) -ne "common") { return $false }
        $acf = Join-Path $steamapps "appmanifest_2246340.acf"
        if (-not (Test-Path -LiteralPath $acf)) { return $false }
        $m = [regex]::Match([IO.File]::ReadAllText($acf), '"installdir"\s+"([^"]+)"')
        return ($m.Success -and ($m.Groups[1].Value -eq (Split-Path $dir -Leaf)))
    } catch { return $false }
}

function Get-WildsProcs {
    $main = @(); $beta = @()
    foreach ($p in @(Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue)) {
        $path = $null; try { $path = $p.Path } catch { }
        if (Test-MainWildsExe $path) { $main += $p } else { $beta += $p }
    }
    return @{ Main = $main; Beta = $beta }
}
function Test-Game { return ((Get-WildsProcs).Beta.Count -gt 0) }
function Test-MainGame { return ((Get-WildsProcs).Main.Count -gt 0) }

function Test-StubUp {
    try {
        return [bool](Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -match 'stub_server\.py' })
    } catch { return $false }
}

function Stop-ForMainGame {
    Write-Log "The main Monster Hunter Wilds started, running Stop ([3]): stopping the fake server + restoring hosts"
    try { [IO.File]::WriteAllText((Join-Path $logs "main_guard.flag"), (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) } catch { }
    try {
        Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -match 'stub_server\.py' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Log ("    fake server stopped PID " + $_.ProcessId) }
    } catch { }
}
function Test-StopAsked { return (Test-Path -LiteralPath $stopFile) }

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Log "Not running as administrator, exiting"
    exit 1
}

[System.IO.File]::WriteAllText($pidFile, [string]$PID)
Write-Log ("Start PID " + $PID + "  (waiting for the game " + $AppearTimeout + "s)")

$script:EndReason = ""
try {
    Invoke-Tool "install_hosts.ps1"

    $t0 = Get-Date
    $appeared = $false
    while ($true) {
        if (Test-Game) { $appeared = $true; break }
        if (Test-StopAsked) { Write-Log ("Stop requested"); $script:EndReason = "stop"; break }
        if (Test-MainGame) { Stop-ForMainGame; $script:EndReason = "main"; break }
        if (((Get-Date) - $t0).TotalSeconds -ge $AppearTimeout) { Write-Log ("The game did not start, exiting"); break }
        Start-Sleep -Seconds 2
    }
    if ($appeared) { Write-Log "Game detected" }

    $goneSince = $null
    while ($appeared) {
        if (Test-StopAsked) { Write-Log ("Stop requested"); $script:EndReason = "stop"; break }
        if (Test-MainGame) { Stop-ForMainGame; $script:EndReason = "main"; break }
        if (Test-Game) {
            if ($goneSince) { Write-Log "Game started again" }
            $goneSince = $null
        } elseif (-not $goneSince) {
            $goneSince = Get-Date
        } elseif (((Get-Date) - $goneSince).TotalSeconds -ge $Grace) {
            Write-Log "Game closed"
            break
        }
        Start-Sleep -Seconds 2
    }
} finally {
    Invoke-Tool "uninstall_hosts.ps1"
    Write-Log "Done (hosts restored)"
}

if ($script:EndReason -ne "stop" -and $script:EndReason -ne "main" -and -not (Test-StopAsked)) {
    if (Test-StubUp) { Write-Log "Watching for the main game while the fake server is running" }
    while (Test-StubUp) {
        if (Test-StopAsked) { Write-Log ("Stop requested"); break }
        if (Test-MainGame) { Stop-ForMainGame; break }
        Start-Sleep -Seconds 3
    }
    Write-Log "Stopped watching"
}
Remove-Item -LiteralPath $stopFile -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
