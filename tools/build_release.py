"""Build the release ZIP for Nexus Mods from this repository. Start it with build_release.ps1.

Copies the kit files into a staging folder, adds the bundled Python and writes dist/<FILE of NAME.txt>-v<VERSION>.zip.
check.py looks at the result first: anything not English, any network or update code, any archive inside the package and
any script that does not parse stops the build with file:line.
"""
import argparse
import ast
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402

NOTE = "_downloads/PUT_FILES_HERE.txt"
# In the repository, but not in the ZIP. Every pattern has to match something, so this list cannot go stale.
LEAVE_OUT = ["tools/*", "tests/*", ".gitattributes", ".gitignore", "_b/steam_input_fix/build.ps1", "_b/steam_input_fix/gen_stubs.py",
             "_b/steam_input_fix/proxy.c", "_b/texture_close_fix/*"]
MAYBE = ["NEXUS_PAGE.md", "docs/images/src/*"]          # may be missing: the mod page text and what the pictures are made from
DOCUMENTS = ["README.md", "docs"]


def git(*args, root=ROOT):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True).stdout.decode("utf-8")


def name(key, root=ROOT):
    """TITLE, SHORT or FILE from NAME.txt, the only place that holds the name of the kit."""
    values = dict(x.split("=", 1) for x in (root / "NAME.txt").read_text(encoding="utf-8").splitlines() if "=" in x and x[0] != "#")
    value = values.get(key, "").strip()
    rule = r"[A-Za-z0-9][A-Za-z0-9._-]*" if key == "FILE" else r"[A-Za-z0-9][A-Za-z0-9 .,_'()-]*"
    if not re.fullmatch(rule, value):
        raise ValueError(f"NAME.txt: {key} is missing or has characters that cmd or a file name cannot take: {value!r}")
    return value


def unfilled(root=ROOT):
    """Places in the documents that still hold a {{NAME}} to fill in."""
    found = []
    for rel in ["NEXUS_PAGE.md", *(f for f in kit_files(root) if f.endswith(".md"))]:
        text = (root / rel).read_text(encoding="utf-8") if (root / rel).is_file() else ""
        found += [f"{rel}:{n}: {m}" for n, line in enumerate(text.split("\n"), 1) for m in re.findall(r"\{\{\w+\}\}", line)]
    return found


def line_ends(rel, data):
    """The bytes a text file has in the package, whatever git did to the working copy."""
    if rel.startswith("_b/content/") or Path(rel).suffix.lower() in check.BINARY:
        return data
    data = data.replace(b"\r\n", b"\n")
    return data.replace(b"\n", b"\r\n") if Path(rel).suffix.lower() in (".cmd", ".ps1", ".txt") or rel in ("LICENSE", "VERSION") else data


def kit_files(root=ROOT):
    files = [f for f in git("ls-files", "-z", "--cached", "--others", "--exclude-standard", root=root).split("\0") if f and (root / f).is_file()]
    drop = set()
    for pattern in LEAVE_OUT + MAYBE:
        hit = fnmatch.filter(files, pattern)
        if not hit and pattern not in MAYBE:
            raise ValueError(f"build_release.py LEAVE_OUT: {pattern} matches no file")
        drop.update(hit)
    return sorted(set(files) - drop)


def stage(out, root=ROOT):
    for rel in kit_files(root):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(line_ends(rel, (root / rel).read_bytes()))


def downloads_note(root=ROOT):
    """The note in _downloads, from the same table that content.py checks the files against."""
    tree = ast.parse((root / "_b/tools/content.py").read_text(encoding="utf-8"))
    tools = next(ast.literal_eval(n.value) for n in tree.body
                 if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "TOOLS")
    lines = ["Menu [+] (main-game monsters) needs these two official files. The kit does not download anything by itself.",
             "Download them with your browser and put them in this folder. Do not unzip them.", ""]
    for tool, (url, sha) in tools.items():
        lines += [tool, "  " + url, "  SHA-256 " + sha, ""]
    return "\n".join(lines + ["The kit checks the SHA-256 before it uses a file, so only exactly these versions work."]) + "\n"


def bundle_state(folder):
    """(files that are ready, files that are missing or wrong)"""
    bundle = json.loads((HERE / "bundle.json").read_text(encoding="utf-8"))
    ready, wrong = [], []
    for item in [bundle["python"], *bundle["wheels"]]:
        path = folder / item["file"]
        ok = path.is_file() and path.stat().st_size == item["size"] and \
            hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        (ready if ok else wrong).append(item)
    return ready, wrong


def fetch(folder):
    """Only with -Fetch: get the pinned files once and keep them outside git."""
    folder.mkdir(parents=True, exist_ok=True)
    for item in bundle_state(folder)[1]:
        print(f"  downloading {item['file']}  {item['size']:,} bytes  {item['url']}", flush=True)
        with urllib.request.urlopen(item["url"], timeout=120) as response:
            data = response.read(item["size"] + 1)
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("SHA-256 does not match: " + item["file"])
        (folder / item["file"]).write_bytes(data)


def unzip(archive, target):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if not (target / info.filename).resolve().is_relative_to(target.resolve()):
                raise ValueError(f"unsafe path in {archive.name}: {info.filename}")
        z.extractall(target)


def write_python(out, folder):
    """_runtime/python: the embeddable Python plus the wheels, unpacked and ready to run."""
    ready, wrong = bundle_state(folder)
    if wrong:
        raise ValueError("files to bundle are missing in " + str(folder) + " (run build_release.ps1 -Fetch once, or -NoBundle for a test):\n"
                         + "\n".join(f"  {x['file']}  {x['size']:,} bytes  {x['url']}" for x in wrong))
    python = out / "_runtime" / "python"
    site = python / "Lib" / "site-packages"
    site.mkdir(parents=True)
    unzip(folder / ready[0]["file"], python)
    for path in python.glob("*._pth"):       # it would hide the kit's own script folders from import
        path.unlink()
    for path in python.glob("python3*.zip"):    # the standard library. Nexus Mods refuses archives inside an archive
        unzip(path, python / "Lib")
        path.unlink()
    lines = ["", "## Bundled Python runtime", "",
             "The folder `_runtime/python` holds the unmodified files of these packages (Python's `._pth` file is left out, and its "
             "standard library ZIP is unpacked into `Lib`).",
             "The full licence texts are in the files named here.", ""]
    for item in ready:
        if item is not ready[0]:
            unzip(folder / item["file"], site)
            info = next(site.glob(f"{item['name']}-{item['version']}.dist-info"))
            texts = [p for p in sorted(info.rglob("*")) if p.is_file() and p.name.upper().startswith(("LICEN", "COPYING", "NOTICE"))]
        else:
            texts = [python / "LICENSE.txt"]
        if not texts or not all(p.is_file() for p in texts):
            raise ValueError("no licence text in " + item["file"])
        lines += [f"### {item['name']} {item['version']}", "", f"- Source: {item['home']}", f"- Package: {item['url']}",
                  f"- License: {item['license']}", "- License text: " + ", ".join(f"`{p.relative_to(out).as_posix()}`" for p in texts), ""]
    notices = out / "THIRD_PARTY_NOTICES.md"
    text = notices.read_text(encoding="utf-8").rstrip("\n") + "\n" + "\n".join(lines)
    notices.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    run = subprocess.run([str(python / "python.exe"), "-B", "-c",
                          "import sys, msgpack, h2.connection, cryptography.x509, cryptography.hazmat.bindings._rust;"
                          "print(sys.version.split()[0], h2.__file__)"], capture_output=True, timeout=60)
    result = run.stdout.decode("utf-8", "replace").strip()
    if run.returncode or str(python.resolve()).lower() not in result.lower():
        raise ValueError("the bundled Python does not run: " + result + run.stderr.decode("utf-8", "replace")[-500:])
    return result.split()[0]


def write_zip(out, target, folder):
    """Files in a fixed order with the time of the last commit: the same commit gives the same ZIP."""
    stamp = time.gmtime(max(int(git("log", "-1", "--format=%ct")), 315532800))[:6]
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(p for p in out.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(folder + "/" + path.relative_to(out).as_posix(), stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes())
    os.replace(part, target)


def build(out, bundle=None, require_docs=False):
    """Fill the empty folder out with the finished package. Returns (what the documents still need, version of the bundled Python)."""
    name("TITLE"), name("SHORT"), name("FILE")
    missing = [x + " is missing" for x in DOCUMENTS if not (ROOT / x).exists()] + [x + " is not filled in" for x in unfilled()]
    if missing and require_docs:
        raise ValueError("the documents are not finished:\n  " + "\n  ".join(missing))
    if (ROOT / NOTE).read_text(encoding="utf-8") != downloads_note():
        raise ValueError(NOTE + " does not match TOOLS in _b/tools/content.py: run python tools/build_release.py --note")
    stage(out)
    python = write_python(out, bundle) if bundle else None
    found = check.problems(out)
    if found:
        raise ValueError(f"{len(found)} problem(s):\n  " + "\n  ".join(found))
    return missing, python


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dist", type=Path, default=ROOT / "dist")
    ap.add_argument("--bundle", type=Path, default=HERE / "_bundle", help="folder with the files of bundle.json")
    ap.add_argument("--fetch", action="store_true", help="download the pinned files into the bundle folder first")
    ap.add_argument("--no-bundle", action="store_true", help="test build without Python; the file name says so")
    ap.add_argument("--require-docs", action="store_true", help="stop when a document is missing or not filled in (use it for a release)")
    ap.add_argument("--keep", type=Path, help="also leave the unpacked package in this new folder")
    ap.add_argument("--note", action="store_true", help="only write " + NOTE + " again")
    a = ap.parse_args()
    if a.note:
        (ROOT / NOTE).write_text(downloads_note(), encoding="utf-8", newline="\r\n")
        return 0
    try:
        if a.fetch:
            fetch(a.bundle)
        with tempfile.TemporaryDirectory(prefix="release-", ignore_cleanup_errors=True) as folder:
            out = Path(folder) / name("FILE")
            out.mkdir()
            missing, python = build(out, None if a.no_bundle else a.bundle, a.require_docs)
            version = (out / "VERSION").read_text(encoding="utf-8").strip()
            target = a.dist / (f"{name('FILE')}-v{version}" + ("-NO-PYTHON" if a.no_bundle else "") + ".zip")
            write_zip(out, target, name("FILE"))
            count = sum(1 for p in out.rglob("*") if p.is_file())
            if a.keep:
                shutil.copytree(out, a.keep)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print("BUILD FAILED\n" + str(error))
        return 1
    for x in missing:
        print("  [WARN] documents: " + x)
    if git("status", "--porcelain").strip():
        print("  [WARN] built from uncommitted changes")
    print("  [WARN] built without Python: for tests only, do not publish" if a.no_bundle else "  bundled Python " + python)
    print(f"  {target}\n  {target.stat().st_size:,} bytes, {count} files\n  SHA-256 {hashlib.sha256(target.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
