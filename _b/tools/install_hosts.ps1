# Points the server names of the beta to this PC in the hosts file, after a backup. Needs administrator rights.
# The address comes from _b\stub\bind.conf. hosts cannot change a port, so the local server has to use 443; if another program
# has 127.0.0.1:443, write "127.0.0.2 443" there.
$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "hosts_file.ps1")   # $hostsPath, $marker, Remove-HostsBlock, Write-HostsFile ...
$backup    = Join-Path $PSScriptRoot "hosts.bak_offline"

$stubIP = "127.0.0.1"
$bindConf = Join-Path (Split-Path $PSScriptRoot -Parent) "stub\bind.conf"
if (Test-Path $bindConf) {
    foreach ($line in (Get-Content $bindConf -Encoding UTF8)) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith("#")) { continue }
        $parts = $t -split '\s+'
        if ($parts.Count -ge 1 -and $parts[0]) { $stubIP = $parts[0] }
        break
    }
}
if ($stubIP -in @("0.0.0.0", "::", "*", "[::]")) { $stubIP = "127.0.0.1" }

$domains = @(
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "mtms.rebe.capcom.com",
    "mmr.rebe.capcom.com",
    "nkm.rebe.capcom.com",
    "wlt.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
    "api.obt.wilds.monsterhunter.com",
    "notify.obt.wilds.monsterhunter.com",
    "cdn.obt.wilds.monsterhunter.com",
    "selector.gs.capcom.com",
    "obt-ascendance-hunter-profile.s3.ap-northeast-1.amazonaws.com"
)

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "Administrator rights needed. Running it from menu [1] / [7] shows the prompt." -ForegroundColor Red
    exit 1
}

Clear-HostsWriteError
if (-not (Test-Path $backup)) {
    Copy-Item $hostsPath $backup -Force
    Write-Host ("Original hosts backup -> " + $backup)
}

$lines = Get-Content $hostsPath

if ($lines -match [regex]::Escape($marker)) {
    Write-Host "Found old entries, removing them and writing new ones." -ForegroundColor Yellow
}
$lines = Remove-HostsBlock $lines

$conflictPattern = '^\s*(?<ip>[0-9a-fA-F\.:]+)\s+(?<names>[^#\r\n]+)'
$cleaned = @()
$conflicts = @()
foreach ($l in $lines) {
    $m = [regex]::Match($l, $conflictPattern)
    if ($m.Success) {
        $ip = $m.Groups['ip'].Value
        $names = $m.Groups['names'].Value -split '\s+' | Where-Object { $_ }
        $hit = @($names | Where-Object { $domains -contains $_ })
        if ($hit.Count -gt 0 -and $ip -ne $stubIP) {
            $conflicts += $l
            $cleaned += ("# [commented out by the offline kit for the beta] " + $l)
            continue
        }
    }
    $cleaned += $l
}
$lines = $cleaned

if ($conflicts.Count -gt 0) {
    Write-Host ("Commented out " + $conflicts.Count + " lines that pointed elsewhere (possibly added by a game booster):") -ForegroundColor Yellow
    foreach ($c in $conflicts) { Write-Host ("    " + $c.Trim()) -ForegroundColor DarkYellow }
}

$block = @($marker, "# Added by the offline kit while the beta runs. Remove it with Start.cmd -> [3] Stop")
foreach ($d in $domains) { $block += ($stubIP + "`t" + $d) }
$block += $markerEnd

$final = @($lines) + @("") + $block
try { Write-HostsFile $final }
catch { Write-HostsWriteError $_; exit 1 }

Write-Host ("hosts set up (" + $stubIP + "):") -ForegroundColor Green
foreach ($d in $domains) { Write-Host ("  " + $stubIP + "  " + $d) }

ipconfig /flushdns 2>&1 | Out-Null

Write-Host "`nAddress check:"
$bad = 0
foreach ($d in $domains) {
    $r = Resolve-DnsName $d -Type A -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | Select-Object -First 1
    $ip = if ($r) { $r.IPAddress } else { "" }
    if ($ip -eq $stubIP) {
        Write-Host ("  [OK] {0,-58} -> {1}" -f $d, $ip) -ForegroundColor Green
    } else {
        $bad++
        Write-Host ("  [!!] {0,-58} -> {1}" -f $d, $(if ($ip) { $ip } else { 'lookup failed' })) -ForegroundColor Red
    }
}
if ($bad -gt 0) {
    Write-Host ("`n" + $bad + " addresses do not go to " + $stubIP + ". Turn off antivirus hosts protection, VPN and boosters and try again.") -ForegroundColor Red
    Write-Host "If you cannot find the cause, run Diagnose.cmd." -ForegroundColor Yellow
} else {
    Write-Host "`nAll addresses point to this PC." -ForegroundColor Green
}
