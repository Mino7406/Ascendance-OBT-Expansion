# Build the release ZIP for Nexus Mods (for maintainers; tools\ is not part of the ZIP):
#   dist\<FILE of NAME.txt>-v<VERSION>.zip
#
#   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -RequireDocs
#
#   -RequireDocs  stop when README.md or docs\ is missing or still has a {{NAME}} to fill in (use this for a release)
#   -Fetch        first download the Python files listed in tools\bundle.json into tools\_bundle (once, about 16 MB)
#   -NoBundle     test build without Python; the ZIP name ends in -NO-PYTHON
#   -Keep <dir>   also leave the unpacked package in this new folder
# Needs git and Python 3.12 or newer. Never uploads anything.
param([switch]$RequireDocs, [switch]$Fetch, [switch]$NoBundle, [string]$Keep, [string]$Python = "python")
$ErrorActionPreference = "Stop"
& $Python -c "import sys; sys.exit(sys.version_info < (3, 12))"
if ($LASTEXITCODE -ne 0) { Write-Host "Python 3.12 or newer is needed (-Python <path>)" -ForegroundColor Red; exit 1 }
$list = @("-B", (Join-Path $PSScriptRoot "build_release.py"))
if ($RequireDocs) { $list += "--require-docs" }
if ($Fetch) { $list += "--fetch" }
if ($NoBundle) { $list += "--no-bundle" }
if ($Keep) { $list += @("--keep", $Keep) }
& $Python @list
exit $LASTEXITCODE
