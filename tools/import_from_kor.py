"""Bring changes of the Korean kit into this repository. Start it with import_from_kor.ps1.

The Korean kit (https://github.com/Mino7406/mhwilds-offline-lab_KOR) is where most fixes are made. This repository started as
its English version and then went its own way: no updater, no crash log sending, no Steam emulator, no downloads, consent
answers for every game language. Those differences are not listed anywhere, they simply are the files as they are here.
So an import is a merge of three versions of every file:

  base     the Korean file of the last import, put into English by transform.py and ps_english.ps1
  theirs   the Korean file of now, put into English the same way
  ours     the file in this repository

What changed between base and theirs goes into ours. imported_from.json remembers the git object of every Korean file that
is already in here. A change inside code this edition does not have is left out and listed. If both sides changed the same
lines, the file gets conflict marks (<<<<<<< ours) and the tool ends with exit code 1.

Only kit files can change: Start.cmd, Diagnose.cmd, _kit, _b, LICENSE, THIRD_PARTY_NOTICES.md, VERSION and the note in
_downloads. README.md, docs, NEXUS_PAGE.md, NAME.txt, tools and tests belong to this repository. Nothing is committed.
"""
import argparse
import fnmatch
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_release  # noqa: E402
import check  # noqa: E402
import transform  # noqa: E402

RECORD = "tools/imported_from.json"
KIT = ["Start.cmd", "\uc9c4\ub2e8.cmd", "LICENSE", "THIRD_PARTY_NOTICES.md", "VERSION", "_kit/*", "_b/*"]
RENAME = {"\uc9c4\ub2e8.cmd": "Diagnose.cmd"}
# Korean kit files that this edition does not have
SKIP = {
    "no internet access (Nexus file rules)": ["_kit/kit/update.ps1", "_b/crash_relay.txt", "_b/removed_files.txt"],
    "no Steam emulator": ["_kit/kit/steam.ps1", "_b/steam_emu/*"],
    "English only": ["_b/tools/kitlang.py", "_b/README.md", "_b/STATUS.md"],
    "developer files that no menu item uses": ["_b/run_server.ps1", "_b/stub/routes.example.json", "_b/tools/make_release.ps1",
                                               "_b/tools/hosts_guard.ps1", "_b/tools/switch_mode.ps1", "_b/tools/install_ca.ps1"],
}
BOM = b"\xef\xbb\xbf"


def git(root, *args, text=True):
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if done.returncode:
        raise ValueError("git " + " ".join(args[:3]) + ": " + done.stderr.decode("utf-8", "replace").strip())
    return done.stdout.decode("utf-8") if text else done.stdout


def kor_files(kor, ref):
    """{path in the Korean repository: git object} of the kit files that belong in this edition"""
    out = {}
    for row in git(kor, "ls-tree", "-r", "-z", ref).split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            if any(fnmatch.fnmatchcase(path, p) for p in KIT) and \
                    not any(fnmatch.fnmatchcase(path, p) for group in SKIP.values() for p in group):
                out[path] = meta.split()[2]
    if not {"Start.cmd", "VERSION"} <= set(out) or not any(x.startswith("_kit/") for x in out):
        raise ValueError(f"{kor} ({ref}) does not look like the Korean kit")
    return out


def english(kor, blobs):
    """{path: (text or None for a binary file, bytes)} for {path: git object}. Raises before anything is written."""
    out, scripts, errors = {}, [], []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for path, blob in blobs.items():
            data = git(kor, "cat-file", "blob", blob, text=False)
            if Path(path).suffix.lower() in check.BINARY:
                out[path] = (None, data)
                continue
            text = data.decode("utf-8-sig").replace("\r\n", "\n")
            for old, new in RENAME.items():
                text = text.replace(old, new)
            try:
                text = transform.text(path, text)
            except (ValueError, SyntaxError) as error:
                errors.append(str(error))
            if path.endswith(".ps1"):
                target = Path(folder) / f"{len(scripts):03}" / Path(path).name
                target.parent.mkdir()
                target.write_bytes(text.encode("utf-8"))
                scripts.append((path, target))
            out[path] = (text, data)
        if scripts:
            listing = Path(folder) / "files.txt"
            listing.write_text("\n".join(str(t) for _, t in scripts), encoding="utf-8")
            done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "ps_english.ps1"),
                                   "-List", str(listing)], capture_output=True, timeout=300)
            if done.returncode:
                errors.append((done.stdout + done.stderr).decode("utf-8", "replace").strip())
            for path, target in scripts:
                out[path] = (target.read_bytes().decode("utf-8-sig").replace("\r\n", "\n"), out[path][1])
    if errors:
        raise ValueError("no English text for:\n  " + "\n  ".join(errors))
    return out


def merge(ours, base, theirs):
    """(text, number of conflicts, changed lines left out because this edition does not have the code around them)"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        names = []
        for label, value in (("ours", ours), ("base", base), ("theirs", theirs)):
            path = Path(folder) / label
            path.write_bytes(value.encode("utf-8"))
            names.append(str(path))
        done = subprocess.run(["git", "merge-file", "-p", "--diff3", "-L", "ours", "-L", "base", "-L", "theirs", *names], capture_output=True)
        if done.returncode < 0 or done.returncode > 127:
            raise ValueError("git merge-file: " + done.stderr.decode("utf-8", "replace"))
    lines, out, left, conflicts, i = done.stdout.decode("utf-8").split("\n"), [], [], 0, 0
    while i < len(lines):
        if lines[i] != "<<<<<<< ours":
            out.append(lines[i])
            i += 1
            continue
        a, b, z = (lines.index(x, i) for x in ("||||||| base", "=======", ">>>>>>> theirs"))
        if any(x.strip() for x in lines[i + 1:a]):
            conflicts += 1
            out += lines[i:z + 1]
        else:
            left += [x for x in lines[b + 1:z] if x.strip() and x not in lines[a + 1:b]]
        i = z + 1
    return "\n".join(out), conflicts, left


def encoded(rel, text, raw):
    """Text in the form its kind of file needs. A content file keeps the line ends of the Korean one: it is checked byte for byte."""
    data = text.encode("utf-8")
    if rel.startswith("_b/content/"):
        return data.replace(b"\n", b"\r\n") if b"\r\n" in raw else data
    return (BOM if raw.startswith(BOM) else b"") + build_release.line_ends(rel, data)


def run(kor, root=build_release.ROOT, ref="HEAD", mark=False, show=print):
    """Merge the Korean kit of ref into root. Returns the number of things a person has to look at."""
    if git(root, "status", "--porcelain").strip():
        raise ValueError("this repository has uncommitted changes. Commit them first, so an import can always be undone with git")
    commit = git(kor, "rev-parse", "--verify", ref + "^{commit}").strip()
    now = kor_files(kor, commit)
    record = root / RECORD
    before = json.loads(record.read_text(encoding="utf-8"))["files"] if record.is_file() else {}
    if ref == "HEAD" and git(kor, "status", "--porcelain").strip():
        show("  [note] the Korean folder has uncommitted changes. They are not imported, only its last commit is")
    todo = 0
    if not mark:
        todo = merge_files(kor, root, before, now, show)
    record.write_text(json.dumps({"comment": "Written by import_from_kor.py: the Korean files that are already merged into this repository",
                                  "commit": commit, "version": git(kor, "show", commit + ":VERSION").strip(),
                                  "files": dict(sorted(now.items(), key=lambda x: x[0].encode("unicode_escape")))}, indent=1) + "\n",
                      encoding="utf-8", newline="\n")
    show(f"  Korean version {json.loads(record.read_text(encoding='utf-8'))['version']}, commit {commit[:10]}")
    return todo


def merge_files(kor, root, before, now, show):
    changed = [p for p in now if now[p] != before.get(p)]
    for path, blob in before.items():
        if path in changed or path not in now:
            try:
                git(kor, "cat-file", "-e", blob)
            except ValueError:
                raise ValueError(f"the Korean repository does not have the earlier version of {path} ({blob[:10]}). "
                                 "Use a checkout with the full history (git fetch --unshallow)") from None
    theirs = english(kor, {p: now[p] for p in changed})
    base = english(kor, {p: before[p] for p in before if p in changed or p not in now})
    writes, removes, todo = {}, [], 0
    for path in changed:
        rel = RENAME.get(path, path)
        target, (new, raw) = root / rel, theirs[path]
        if path not in before:
            if target.exists():
                raise ValueError(f"{rel} is new in the Korean kit, but this repository already has a file of that name")
            show(f"  new       {rel}")
            writes[target] = raw if new is None else encoded(rel, new, raw)
            continue
        old, old_raw = base[path]
        if not target.is_file():
            show(f"  [LOOK]    {rel} changed in the Korean kit, but it was removed here")
            todo += 1
        elif new is None:
            if target.read_bytes() == old_raw:
                show(f"  replaced  {rel}")
                writes[target] = raw
            elif target.read_bytes() != raw:
                show(f"  [LOOK]    {rel} is a binary file that changed on both sides, kept as it is here")
                todo += 1
        elif new != old:
            ours = target.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
            text, conflicts, left = merge(ours, old, new)
            if text != ours:
                show(f"  merged    {rel}")
                writes[target] = encoded(rel, text, raw)
            if left:
                show(f"  left out  {rel}: {len(left)} changed line(s) in code this edition does not have")
                for x in left[:12]:
                    show("              " + x.strip()[:140])
            if conflicts:
                show(f"  [LOOK]    {rel}: {conflicts} conflict(s), search for <<<<<<<")
                todo += conflicts
    for path in before:
        if path not in now:
            rel = RENAME.get(path, path)
            target, (old, old_raw) = root / rel, base[path]
            if not target.is_file():
                continue
            same = target.read_bytes() == old_raw if old is None else target.read_bytes().decode("utf-8-sig").replace("\r\n", "\n") == old
            if same:
                show(f"  removed   {rel}")
                removes.append(target)
            else:
                show(f"  [LOOK]    {rel} was removed from the Korean kit, but it was changed here. Kept")
                todo += 1
    for target, data in writes.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for target in removes:
        target.unlink()
    note = root / build_release.NOTE
    if note.is_file() and note.read_text(encoding="utf-8") != build_release.downloads_note(root):
        note.write_text(build_release.downloads_note(root), encoding="utf-8", newline="\r\n")
        show(f"  updated   {build_release.NOTE}")
    if not writes and not removes and not todo:
        show("  nothing to change")
    return todo


def python_version(kor, ref, show):
    """The bundled Python should be the one the Korean kit was tested with."""
    common = git(kor, "show", ref + ":_kit/kit/common.ps1")
    python = json.loads((HERE / "bundle.json").read_text(encoding="utf-8"))["python"]
    if not re.search(re.escape(python["sha256"]), common, re.I):
        show(f"  [note] the Korean kit uses another Python than tools/bundle.json ({python['version']})")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kor", type=Path, help="folder of the Korean repository")
    ap.add_argument("--ref", default="HEAD", help="commit, branch or tag to import (default: the last commit)")
    ap.add_argument("--mark", action="store_true", help="change no kit file, only record this commit as imported")
    a = ap.parse_args()
    try:
        todo = run(a.kor, ref=a.ref, mark=a.mark)
        python_version(a.kor, a.ref, print)
        with tempfile.TemporaryDirectory(prefix="import-", ignore_cleanup_errors=True) as folder:
            build_release.stage(Path(folder))
            found = check.problems(Path(folder))
        open_merge = {x.split(":")[0] for x in found if "unfinished merge" in x}        # already listed above
        found = [x for x in found if x.split(":")[0] not in open_merge]
    except (ValueError, OSError) as error:
        print("IMPORT STOPPED\n" + str(error))
        return 1
    for x in found:
        print("  [LOOK]    " + x)
    if todo or found:
        print(f"\n{todo + len(found)} thing(s) to look at. Fix them, run the tests, then commit. To undo the import: git checkout . and then git clean -fd _b _kit")
        return 1
    print("\nDone. Look at git diff, run the tests, then commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
