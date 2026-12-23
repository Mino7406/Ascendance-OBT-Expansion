# Build step: make .ps1 files English only, with PowerShell's own parser (not regular expressions).
#   Tr "ko" "en" -> "en";  if ($script:KitLang -eq "en") {A} else {B} -> A;  the language setup block and Korean/Chinese comments go.
# -List: a UTF-8 text file with one full path per line. Files are rewritten in place (UTF-8 with BOM, CRLF).
param([Parameter(Mandatory = $true)][string]$List)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$Cjk = '[\u1100-\u11ff\u203b\u3000-\u30ff\u3130-\u318f\u3400-\u9fff\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff00-\uffef]'
$bad = 0

function Read-Ast([string]$text, [string]$name) {
    $tokens = $null; $errors = $null
    $ast = [Management.Automation.Language.Parser]::ParseInput($text, [ref]$tokens, [ref]$errors)
    if ($errors.Count) { throw ($name + ":" + $errors[0].Extent.StartLineNumber + ": " + $errors[0].Message) }
    return @{ Ast = $ast; Tokens = $tokens }
}

# Replace the outermost edits (Start, End, Text); overlapping inner ones wait for the next round.
function Set-Edits([string]$text, $edits) {
    $done = New-Object Collections.Generic.List[object]; $last = -1
    foreach ($e in ($edits | Sort-Object { $_.Start }, { -$_.End })) { if ($e.Start -ge $last) { $done.Add($e); $last = $e.End } }
    for ($i = $done.Count - 1; $i -ge 0; $i--) { $text = $text.Substring(0, $done[$i].Start) + $done[$i].Text + $text.Substring($done[$i].End) }
    return $text
}

function Convert-Text([string]$text, [string]$name) {
    # language setup: $script:KitLang = .., the try block that reads lang.txt, $env:KIT_LANG = .., function Tr
    $p = Read-Ast $text $name
    $edits = @(foreach ($s in $p.Ast.EndBlock.Statements) {
        $t = $s.Extent.Text
        if (($s -is [Management.Automation.Language.AssignmentStatementAst] -and $s.Left.Extent.Text -in @('$script:KitLang', '$env:KIT_LANG')) -or
            ($s -is [Management.Automation.Language.TryStatementAst] -and $t.Contains('lang.txt')) -or
            ($s -is [Management.Automation.Language.FunctionDefinitionAst] -and $s.Name -eq 'Tr')) {
            @{ Start = $s.Extent.StartOffset; End = $s.Extent.EndOffset; Text = "" }
        }
    })
    if ($edits.Count) { $text = Set-Edits $text $edits }
    while ($true) {
        $p = Read-Ast $text $name
        $edits = @()
        foreach ($n in $p.Ast.FindAll({ param($a) $a -is [Management.Automation.Language.IfStatementAst] }, $true)) {
            if ($n.Clauses[0].Item1.Extent.Text -eq '$script:KitLang -eq "en"') {
                $b = $n.Clauses[0].Item2.Statements
                $s = $b[0].Extent.StartOffset; $e = $b[$b.Count - 1].Extent.EndOffset
                $edits += @{ Start = $n.Extent.StartOffset; End = $n.Extent.EndOffset; Text = $text.Substring($s, $e - $s) }
            }
        }
        foreach ($n in $p.Ast.FindAll({ param($a) $a -is [Management.Automation.Language.CommandAst] -and $a.GetCommandName() -eq 'Tr' }, $true)) {
            if ($n.CommandElements.Count -ne 3) { throw ($name + ":" + $n.Extent.StartLineNumber + ": Tr needs two texts") }
            $s = $n.Extent.StartOffset; $e = $n.Extent.EndOffset
            # (Tr "ko" "en") -> "en" where the parentheses are not needed
            if ($s -gt 1 -and $text[$s - 1] -eq '(' -and $text[$e] -eq ')' -and $text[$s - 2] -match '[\s(]' -and
                ($e + 1 -ge $text.Length -or $text[$e + 1] -match '[\s)]') -and $n.CommandElements[2] -is [Management.Automation.Language.StringConstantExpressionAst]) { $s--; $e++ }
            $edits += @{ Start = $s; End = $e; Text = $n.CommandElements[2].Extent.Text }
        }
        if (-not $edits.Count) { break }
        $text = Set-Edits $text $edits
    }
    # comments: a whole block of comment lines goes when any of its lines is Korean or Chinese
    $p = Read-Ast $text $name
    $lines = $text -split "`n"
    $own = @{}; $drop = @{}; $cut = @{}
    foreach ($t in ($p.Tokens | Where-Object { $_.Kind -eq 'Comment' })) {
        $a = $t.Extent.StartLineNumber; $z = $t.Extent.EndLineNumber
        if (-not $lines[$a - 1].Substring(0, $t.Extent.StartColumnNumber - 1).Trim()) {
            for ($i = $a; $i -le $z; $i++) { $own[$i] = $true; if ($t.Text -match $Cjk) { $drop[$i] = $true } }
        } elseif ($t.Text -match $Cjk) { $cut[$a] = $t.Extent.StartColumnNumber - 1 }
    }
    foreach ($i in @($drop.Keys)) {
        for ($j = $i - 1; $own[$j]; $j--) { $drop[$j] = $true }
        for ($j = $i + 1; $own[$j]; $j++) { $drop[$j] = $true }
    }
    $out = New-Object Collections.Generic.List[string]
    for ($i = 1; $i -le $lines.Count; $i++) {
        if ($drop[$i]) { continue }
        $l = $lines[$i - 1]
        if ($cut.ContainsKey($i)) { $l = $l.Substring(0, $cut[$i]) }
        $l = $l.TrimEnd()
        if (-not $l -and ($out.Count -eq 0 -or -not $out[$out.Count - 1])) { continue }     # no runs of empty lines
        $out.Add($l)
    }
    $text = ($out -join "`n").TrimEnd() + "`n"
    [void](Read-Ast $text $name)
    return $text
}

foreach ($file in [IO.File]::ReadAllLines($List)) {
    if (-not $file) { continue }
    try {
        $text = [IO.File]::ReadAllText($file).Replace("`r`n", "`n")
        $text = Convert-Text $text ([IO.Path]::GetFileName($file))
        [IO.File]::WriteAllText($file, $text.Replace("`n", "`r`n"), (New-Object System.Text.UTF8Encoding($true)))
    } catch { Write-Output ($file + ": " + $_.Exception.Message); $bad++ }
}
exit $(if ($bad) { 1 } else { 0 })
