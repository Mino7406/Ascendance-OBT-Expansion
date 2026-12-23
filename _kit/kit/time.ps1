param([switch]$Fix)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$pyExe = Get-PythonExe
if (-not $pyExe) {
    Write-Err2 "No Python yet. The folder _runtime\python is missing: extract the whole ZIP again."
    return
}
$routesPath = Join-Path $P.Stub "routes.json"

function ConvertFrom-HexString([string]$hex) {
    if (-not $hex) { return [byte[]]@() }
    $hex = $hex -replace '[\s-]', ''
    if ($hex.Length % 2 -ne 0) { throw "Hex string length is not even" }
    $bytes = New-Object byte[] ($hex.Length / 2)
    for ($i = 0; $i -lt $bytes.Length; $i++) {
        $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16)
    }
    return $bytes
}

Write-Head "Time and beta period check"

if (-not (Test-Path $routesPath)) { Write-Err2 ("File not found: " + $routesPath); return }

$routes = Get-Content $routesPath -Raw -Encoding UTF8 | ConvertFrom-Json
$now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
Write-Info ("Current UTC value: " + $now + "   (" + (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") + " local)")

Write-Info ""
Write-Info "[1] Beta period (system.json -> custom_property)"
$cp = $null
try {
    $sj = $routes.'hjm.rebe.capcom.com'.'/systems/EAR-BX-WW/00010000/system.json'.GET.body
    if ($sj.custom_property) {
        $json = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($sj.custom_property))
        $cp = $json | ConvertFrom-Json
    }
} catch { }

if ($cp) {
    $st = [int64]$cp.obt_info.start_time
    $et = [int64]$cp.obt_info.end_time
    Write-Info ("    start_time = " + $st + "   " + ([DateTimeOffset]::FromUnixTimeSeconds($st).ToString("yyyy-MM-dd HH:mm")))
    Write-Info ("    end_time   = " + $et + "   " + ([DateTimeOffset]::FromUnixTimeSeconds($et).ToString("yyyy-MM-dd HH:mm")))
    if ($et -gt $now + 86400 * 365) { Write-Ok "The beta period is open until the far future (time zone does not matter)" }
    else { Write-Warn2 "The beta period ends soon. Fixing (-Fix) is recommended" }
    if ($cp.url.api) { Write-Info ("    api  = " + $cp.url.api) }
    if ($cp.url.notify) { Write-Info ("    notify = " + $cp.url.notify) }
} else {
    Write-Warn2 "Could not read custom_property"
}

Write-Info ""
Write-Info "[2] Token expiry (rebe_token)"
$jwtFound = 0
foreach ($hp in @(
    @("mtm.rebe.capcom.com", "/v1/steam-steam/sign/EAR-BX-WW", "POST"),
    @("mtm.rebe.capcom.com", "/v1/token/refresh/", "GET")
)) {
    $host0, $path0, $m0 = $hp
    $node = $routes.$host0.$path0.$m0
    if (-not $node -or -not $node.body.__raw_hex) { continue }
    $raw = ConvertFrom-HexString $node.body.__raw_hex
    $txt = [Text.Encoding]::UTF8.GetString($raw)
    if ($txt -match '"rebe_token"\s*:\s*"([^"]+)"') {
        $tok = $Matches[1]
        $parts = $tok.Split(".")
        if ($parts.Count -eq 3) {
            $payloadB64 = $parts[1].Replace("-", "+").Replace("_", "/")
            switch ($payloadB64.Length % 4) { 2 { $payloadB64 += "==" } 3 { $payloadB64 += "=" } }
            try {
                $payload = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($payloadB64)) | ConvertFrom-Json
                $exp = [int64]$payload.exp
                $dt = [DateTimeOffset]::FromUnixTimeSeconds($exp).ToString("yyyy-MM-dd HH:mm")
                Write-Info ("    " + $path0)
                Write-Info ("       exp = " + $exp + "  (" + $dt + ")")
                if ($exp -gt $now) { Write-Ok "       valid" } else { Write-Warn2 "       expired. Fixing (-Fix) is recommended" }
                $jwtFound++
            } catch { Write-Warn2 ("       could not read the contents") }
        }
    }
}
if ($jwtFound -eq 0) { Write-Warn2 "No rebe_token in routes" }

Write-Info ""
Write-Info "[3] Time periods inside responses"
$dry = & $pyExe (Join-Path $P.Tools "normalize_time.py") --dry-run 2>&1
$summary = $dry | Select-String -Pattern "dry-run|total|Safely changed" | Select-Object -Last 1
if ($summary) { Write-Info ("    " + $summary.Line.Trim()) }
if ($dry -match "total 0[ :]") { Write-Ok "No periods to fix" }

Write-Info ""
Write-Info "[4] Date in server responses (for the game's time check)"
$serverPy = Join-Path $P.Stub "stub_server.py"
if (Test-Path $serverPy) {
    $hasDate = (Get-Content $serverPy -Raw -Encoding UTF8) -match "http_date\(\)"
    if ($hasDate) { Write-Ok "on (sends the real UTC date)" }
    else { Write-Warn2 "off" }
}

if ($Fix) {
    Write-Head "Running fix"
    Write-Info "  1) Safely change time periods"
    & $pyExe (Join-Path $P.Tools "normalize_time.py") 2>&1 | ForEach-Object { Write-Host ("     " + $_) -ForegroundColor DarkGray }
    Write-Info "  2) Create a new token (JWT)"
    & $pyExe (Join-Path $P.Tools "refresh_tokens.py") 2>&1 | ForEach-Object { Write-Host ("     " + $_) -ForegroundColor DarkGray }
    Write-Ok "Fix done. The server reloads automatically even while running, no restart needed."
} else {
    Write-Head "Note"
    Write-Info "If everything is normal there is nothing to do. If there is a problem, run the command below:"
    Write-Info ('    powershell -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Fix')
}
