# Removes the local certificate from the current user's root store. No administrator rights needed; Windows asks once.
$ErrorActionPreference = "Stop"

$certs = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
if (-not $certs) {
    Write-Host "This tool's certificate is not installed." -ForegroundColor Yellow
    exit 0
}

foreach ($c in $certs) {
    Write-Host ("Removing {0}  {1}" -f $c.Thumbprint, $c.Subject)
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
    $store.Open("ReadWrite")
    $store.Remove($c)
    $store.Close()
}
Write-Host "Done." -ForegroundColor Green
