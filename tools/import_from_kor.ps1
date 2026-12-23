# Bring the changes of the Korean kit into this repository (for maintainers; details in import_from_kor.py):
#
#   powershell -ExecutionPolicy Bypass -File tools\import_from_kor.ps1 -Kor "C:\path\to\mhwilds-offline-lab_KOR"
#
#   -Kor <folder>  a git checkout of the Korean repository (it is only read)
#   -Ref <name>    commit, branch or tag to import instead of its last commit
#   -Mark          change no kit file, only record this commit as imported
# Refuses to run over uncommitted changes and never commits anything. Exit code 1: there is something to look at.
param([Parameter(Mandatory = $true)][string]$Kor, [string]$Ref = "HEAD", [switch]$Mark, [string]$Python = "python")
$ErrorActionPreference = "Stop"
& $Python -c "import sys; sys.exit(sys.version_info < (3, 12))"
if ($LASTEXITCODE -ne 0) { Write-Host "Python 3.12 or newer is needed (-Python <path>)" -ForegroundColor Red; exit 1 }
$list = @("-B", (Join-Path $PSScriptRoot "import_from_kor.py"), $Kor, "--ref", $Ref)
if ($Mark) { $list += "--mark" }
& $Python @list
exit $LASTEXITCODE
