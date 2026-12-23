"""Checks of a finished package folder. A problem stops build_release.py and is listed by import_from_kor.py.

python tools/check.py <package folder or release ZIP>
"""
import ast
import builtins
import json
import re
import subprocess
import sys
import symtable
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transform import CJK  # noqa: E402

TEXT = {".cmd", ".ps1", ".py", ".json", ".lua", ".md", ".txt", ".conf", ".html", ".css", ".csv", ".xml", ".c", ""}
BINARY = {".dll", ".delta", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
# Characters or code that may stay although a rule below names them: (file, text in the line, reason)
ALLOWED = [
    ("_kit/kit/diagnose.ps1", 'Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 -Uri "https://hjm.rebe.capcom.com/',
     "tests the kit's own local server: runs only while hosts points this name to 127.0.0.1"),
    ("_b/tools/beta_save.py", "Steam emu", "finds the save folder when the user has an emulator from elsewhere; installs nothing"),
    ("_b/tools/main_save.py", "Steam emu", "same, in the summary line"),
]
BANNED = [(re.compile(p, re.I), why) for p, why in (
    (r"Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|Net\.WebClient|HttpClient|\bcurl\b|\bwget\b", "network client"),
    (r"\burllib|\burlopen|http\.client|\bimport requests|\baiohttp|open_connection|\bftplib", "network client"),
    (r"pip install|-m pip|Install-KitPython|KIT_PY_URL", "package download"),
    (r"UPDATE_REPO|Get-UpdateInfo|update\.ps1|api\.github\.com|releases/latest|(?<!\w)\[8\]", "update"),
    (r"crash_relay|workers\.dev|Send-Crash|Get-RelayUrl|discord", "crash log sending"),
    (r"steam_emu|goldberg|install_emu|steam\.ps1|emulator|Steam emu", "Steam emulator"),
    (r"lang\.txt|KIT_LANG|KitLang|KLANG|\bkitlang\b|do_lang", "language switch"),
    (r"upstream", "forwarding to the real servers"),
    (r"^(?:<{7}|\|{7}|>{7}) |^={7}$", "unfinished merge"),
)]


def own(folder):
    """Every file of the package but the bundled Python, which keeps its publishers' files as they are."""
    return [p for p in sorted(folder.rglob("*")) if p.is_file()
            and p.relative_to(folder).parts[:2] != ("_runtime", "python")]


def archives(folder):
    """Nexus Mods refuses a ZIP that holds other archives. Looks at the bundled Python too."""
    marks = (b"PK\x03\x04", b"Rar!", b"7z\xbc\xaf\x27\x1c", b"\x1f\x8b", b"MSCF")
    return [f"{p.relative_to(folder).as_posix()}: archive inside the package" for p in sorted(folder.rglob("*"))
            if p.is_file() and p.read_bytes()[:6].startswith(marks)]


def undefined(text, name):
    """Global names a Python file reads but never defines (a cut that went too far)."""
    known = set(dir(builtins)) | {"__file__", "__name__", "__doc__"}
    used = {}

    def walk(table):
        for s in table.get_symbols():
            if table.get_type() == "module":
                if s.is_assigned() or s.is_imported() or s.is_namespace():
                    known.add(s.get_name())
                elif s.is_referenced():
                    used.setdefault(s.get_name(), table.get_name())
            elif s.is_global() and s.is_referenced():
                used.setdefault(s.get_name(), table.get_name())
            if s.is_declared_global() and s.is_assigned():
                known.add(s.get_name())
        for child in table.get_children():
            walk(child)

    walk(symtable.symtable(text, name, "exec"))
    return sorted(set(used) - known)


def problems(folder):
    folder = Path(folder)
    found = []
    for path in own(folder):
        rel = path.relative_to(folder).as_posix()
        if not rel.isascii():
            found.append(f"{rel}: file name is not ASCII")
        if path.suffix.lower() in BINARY:
            continue
        if path.suffix.lower() not in TEXT:
            found.append(f"{rel}: unknown file type, add it to TEXT or BINARY in check.py")
            continue
        text = path.read_text(encoding="utf-8-sig")
        document = path.suffix == ".md"
        for n, line in enumerate(text.splitlines(), 1):
            if CJK.search(line):
                found.append(f"{rel}:{n}: Korean, Chinese or Japanese text: {line.strip()[:100]}")
            if path.suffix == ".json" and any(CJK.search(chr(int(x, 16))) for x in re.findall(r"\\u([0-9a-fA-F]{4})", line)):
                found.append(f"{rel}:{n}: escaped Korean, Chinese or Japanese text")
            if document or any(rel == f and part in line for f, part, _ in ALLOWED):
                continue            # documents may say that there is no updater, emulator and so on
            for pattern, why in BANNED:
                if pattern.search(line):
                    found.append(f"{rel}:{n}: {why}: {line.strip()[:100]}")
        if path.suffix == ".json":
            try:
                json.loads(text)
            except ValueError as error:
                found.append(f"{rel}: does not parse: {error}")
            for data in re.findall(r'"__raw_hex": "([0-9a-fA-F]*)"', text):     # recorded responses are stored as hex
                body = bytes.fromhex(data).decode("utf-8", "ignore")
                if re.search(CJK.pattern + "{2}", body):
                    found.append(f"{rel}: Korean, Chinese or Japanese text inside a hex body: {body[:80]}")
        if path.suffix == ".py":
            try:
                ast.parse(text)
            except SyntaxError as error:
                found.append(f"{rel}:{error.lineno}: does not parse: {error.msg}")
                continue
            found += [f"{rel}: undefined name {x}" for x in undefined(text, rel)]
        if document:
            found += links(path, text, rel)
        if path.suffix == ".cmd":
            found += command(path.read_bytes(), text, rel, folder)
    return found + archives(folder) + powershell(folder)


def links(path, text, rel):
    """Relative links and pictures have to be in the package, links to a heading need that heading."""
    headings = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"(?m)^#+ (.+?)\s*$", text)}
    found = []
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if target.startswith("#"):
            if target[1:] not in headings:
                found.append(f"{rel}: no heading for the link {target}")
        elif not re.match(r"[a-z]+:", target) and not (path.parent / target).exists():
            found.append(f"{rel}: {target} is not in the package")
    return found


def command(raw, text, rel, folder):
    found = []
    if raw.count(b"\n") != raw.count(b"\r\n"):
        found.append(f"{rel}: needs CRLF line ends")
    if raw.startswith(b"\xef\xbb\xbf"):
        found.append(f"{rel}: must not start with a BOM")
    labels = re.findall(r"(?m)^:(\w+)", text)
    jumps = set(re.findall(r"(?i)\bgoto\s+:?(\w+)", text)) | set(re.findall(r"(?i)\bcall\s+:(\w+)", text))
    found += [f"{rel}: goto {x} has no label" for x in sorted(jumps - set(labels) - {"eof"})]
    found += [f"{rel}: label {x} twice" for x in sorted({x for x in labels if labels.count(x) > 1})]
    found += [f"{rel}: %KITPS%\\{x} is not in the package" for x in re.findall(r"%KITPS%\\([\w.]+)", text)
              if not (folder / "_kit" / "kit" / x).is_file()]
    return found


def powershell(folder):
    """Parse every .ps1 with Windows PowerShell (nothing runs) and find calls to functions that were removed."""
    script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$root = $args[0]
$files = @(Get-ChildItem -LiteralPath $root -Recurse -Filter *.ps1 | Where-Object { $_.FullName -notlike '*\_runtime\python\*' })
$asts = @{}; $defs = @{}
foreach ($f in $files) {
    $rel = $f.FullName.Substring($root.Length + 1).Replace('\', '/')
    $b = [IO.File]::ReadAllBytes($f.FullName)
    if ($b[0] -ne 0xEF) { Write-Output ($rel + ': needs a UTF-8 BOM for Windows PowerShell 5.1') }
    $t = $null; $e = $null
    $asts[$rel] = [Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$t, [ref]$e)
    foreach ($x in $e) { Write-Output ($rel + ':' + $x.Extent.StartLineNumber + ': does not parse: ' + $x.Message) }
    foreach ($d in $asts[$rel].FindAll({ param($a) $a -is [Management.Automation.Language.FunctionDefinitionAst] }, $true)) { $defs[$d.Name] = 1 }
}
foreach ($rel in $asts.Keys) {
    foreach ($c in $asts[$rel].FindAll({ param($a) $a -is [Management.Automation.Language.CommandAst] }, $true)) {
        $n = $c.GetCommandName()
        if (-not $n -or $defs[$n] -or $n -eq 'gcc' -or $n -match '[\\/%]|\.ps1$') { continue }
        if (-not (Get-Command $n -ErrorAction SilentlyContinue)) { Write-Output ($rel + ':' + $c.Extent.StartLineNumber + ': unknown command ' + $n) }
    }
}
"""
    done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                           "& {" + script + "} '" + str(folder.resolve()).replace("'", "''") + "'"],
                          capture_output=True, timeout=120)
    lines = done.stdout.decode("utf-8", "replace").splitlines()
    if done.returncode:
        lines.append("PowerShell check failed: " + done.stderr.decode("utf-8", "replace")[:300])
    return [x for x in lines if x.strip()]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    package = Path(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="check-", ignore_cleanup_errors=True) as unpacked:
        if package.is_file():
            with zipfile.ZipFile(package) as z:
                z.extractall(unpacked)
            package, = Path(unpacked).iterdir()         # one root folder
        result = problems(package)
    print("\n".join(result) or "OK")
    sys.exit(1 if result else 0)
