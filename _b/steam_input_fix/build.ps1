# Builds the proxy winmm.dll of the gamepad fix (for developers; the release ZIP holds the finished winmm.dll).
# Needs: MinGW-w64 gcc (x86_64) and Python
# Use: powershell -ExecutionPolicy Bypass -File _b\steam_input_fix\build.ps1
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$src = Join-Path $env:SystemRoot "System32\winmm.dll"
$def = Join-Path $here "winmm.def"
$stubs = Join-Path $here "stubs.c"
$out = Join-Path $here "winmm.dll"
& py -I (Join-Path $here "gen_stubs.py") $src "winmm.dll" $def $stubs
if ($LASTEXITCODE -ne 0) { throw "gen_stubs.py failed" }
& gcc -shared -O2 -s -o $out (Join-Path $here "proxy.c") $def -static-libgcc
if ($LASTEXITCODE -ne 0) { throw "gcc failed" }
Remove-Item -LiteralPath $def, $stubs -Force
Write-Host ("built: " + $out)
