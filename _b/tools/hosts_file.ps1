# Shared by install_hosts.ps1 and uninstall_hosts.ps1: remove our block and write the hosts file.
# A failed write leaves its reason in _b\logs\hosts_write_error.txt, because both scripts run in a hidden window; menu [3] shows it.
$hostsPath = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$marker    = "# === MHWilds offline stub begin ==="
$markerEnd = "# === MHWilds offline stub end ==="
$hostsErrFile = Join-Path (Split-Path $PSScriptRoot -Parent) "logs\hosts_write_error.txt"

function Remove-HostsBlock($lines) {
    $out = New-Object System.Collections.Generic.List[string]
    $skip = $false
    foreach ($l in @($lines)) {
        if ($null -eq $l) { continue }
        $t = ([string]$l).Trim()
        if ($t -eq $marker) { $skip = $true; continue }
        if ($t -eq $markerEnd) { $skip = $false; continue }
        if (-not $skip) { $out.Add([string]$l) }
    }
    while ($out.Count -gt 0 -and -not $out[$out.Count - 1].Trim()) { $out.RemoveAt($out.Count - 1) }
    return ,$out.ToArray()
}

function Write-HostsFile([string[]]$content) {
    $lock = [int][IO.FileAttributes]'ReadOnly, Hidden, System'
    $orig = [IO.File]::GetAttributes($hostsPath)
    $locked = ([int]$orig -band $lock) -ne 0
    if ($locked) {
        $plain = [int]$orig -band (-bnot $lock)
        if ($plain -eq 0) { $plain = [int][IO.FileAttributes]::Normal }
        [IO.File]::SetAttributes($hostsPath, [IO.FileAttributes]$plain)
    }
    try {
        [IO.File]::WriteAllLines($hostsPath, $content, (New-Object System.Text.UTF8Encoding($false)))
    } finally {
        if ($locked) { try { [IO.File]::SetAttributes($hostsPath, $orig) } catch { } }
    }
}

function Write-HostsWriteError($err) {
    $e = $err.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    $why = $e.Message
    Write-Host ("Could not write the hosts file: " + $why) -ForegroundColor Red
    Write-Host "Your antivirus' hosts protection may be blocking it. Turn it off for a moment and try again." -ForegroundColor Yellow
    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $hostsErrFile -Parent) | Out-Null
        [IO.File]::WriteAllText($hostsErrFile, $why)
    } catch { }
}

function Clear-HostsWriteError { Remove-Item -LiteralPath $hostsErrFile -Force -ErrorAction SilentlyContinue }
