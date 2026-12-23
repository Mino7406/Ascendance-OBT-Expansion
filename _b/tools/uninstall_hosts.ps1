# Removes the lines install_hosts.ps1 wrote to the hosts file. Needs administrator rights.
$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "hosts_file.ps1")   # $hostsPath, $marker, Remove-HostsBlock, Write-HostsFile ...
$backup    = Join-Path $PSScriptRoot "hosts.bak_offline"

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "Administrator rights needed. Running it from menu [1] / [7] shows the prompt." -ForegroundColor Red
    exit 1
}

Clear-HostsWriteError
$lines = Get-Content $hostsPath
if (-not ($lines -match [regex]::Escape($marker))) {
    Write-Host "This tool's hosts entries are not there (original state)." -ForegroundColor Yellow
} else {
    try { Write-HostsFile (Remove-HostsBlock $lines) }
    catch { Write-HostsWriteError $_; exit 1 }
    Write-Host "hosts entries removed." -ForegroundColor Green
}

if (Test-Path $backup) {
    Write-Host ("Original hosts backup: " + $backup)
    Write-Host ("To restore it completely: Copy-Item `"$backup`" `"$hostsPath`" -Force")
}

Write-Host "`nFlushing DNS cache ..."
ipconfig /flushdns | Out-Null
Write-Host "Done."
