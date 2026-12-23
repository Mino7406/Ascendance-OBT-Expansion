# Builds the REFramework plugin against the crash when a loose texture is closed (F62). For developers; the release ZIP holds
# the finished DLL in _b\content.
# Needs: MinGW-w64 gcc (x86_64). The same gcc always gives the same bytes (compare with the SHA-256 in _b\content\monster_common.json)
# Use: powershell -ExecutionPolicy Bypass -File _b\texture_close_fix\build.ps1
$ErrorActionPreference = "Stop"
# The source is given as a relative path: an absolute one changes the bytes of the DLL
Set-Location -LiteralPath $PSScriptRoot
$out = "offline_lab_f62.dll"
& gcc -shared -O2 -s -Wall "-Wl,--no-insert-timestamp" -o $out offline_lab_f62.c -luser32 -static-libgcc
if ($LASTEXITCODE -ne 0) { throw "gcc failed" }
Write-Host ("built: " + $out + "  " + (Get-FileHash -LiteralPath $out).Hash.ToLower())
