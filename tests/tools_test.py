"""Test the maintainer tools: the English conversion, the import from the Korean kit, the checks and the release ZIP.

python -B tests/tools_test.py

Works in temporary folders only. The part that needs the bundled Python (a local server on 127.0.0.1 with throw-away
certificates) runs only when the files of tools/bundle.json are in tools/_bundle; otherwise the test says it was skipped.
"""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import build_release  # noqa: E402
import check  # noqa: E402
import import_from_kor as importer  # noqa: E402
import kit_test  # noqa: E402
import transform  # noqa: E402

BUNDLE = ROOT / "tools" / "_bundle"
KO = "\ud55c\uad6d\uc5b4"                        # "Korean language" in Korean: this file holds no Korean letters
ZH = "\u4e2d\u6587"
fails = kit_test.fails


def conversion():
    source = (f'"""{KO}"""\nfrom kitlang import T\n\n\ndef f(n):\n    """{KO}"""\n    # {KO}\n    # and its second line\n'
              f'    return T("%d{KO}",\n             "%d "\n             "items") % n + f"{{T(\'{KO}\', \'x\')}}"  # {KO}\n\n\n'
              f'def g():\n    """{KO}"""\n\n\nif CFG["upstream_live"]:\n    a = 1\nelse:\n    a = "en" if EN else "ko"\n')
    space, text = {"CFG": {}}, transform.python(source, "t.py")
    exec(text, space)
    assert space["f"](3) == "3 itemsx" and space["a"] == "en" and space["g"]() is None
    assert not re.search(r"#|kitlang|CFG|EN|\bT\(", text) and not check.CJK.search(text), text
    fails(lambda: transform.python(f'T("{KO}")', "t.py"), "t.py:1")
    assert transform.pack(f'{{\n "ko": "{KO} \\"x\\"",\n "en": "a"\n}}', "p.json") == '{\n "en": "a"\n}'


def merging():
    base = "a\nkeep 1\ncut 1\ncut 2\nkeep 2\nb\nc\nd\nlast\n"
    ours = "a\nkeep 1\nkeep 2\nb\nc\nour d\nlast\n"
    text, conflicts, left = importer.merge(ours, base, base.replace("a\n", "new a\n", 1).replace("cut 2", "cut 2 changed"))
    assert (text, conflicts, left) == ("new a\n" + ours[2:], 0, ["cut 2 changed"]), (text, conflicts, left)
    text, conflicts, left = importer.merge(ours, base, base.replace("d\nlast", "their d\nlast"))
    assert conflicts == 1 and not left and "<<<<<<< ours\nour d\n" in text and "their d" in text, text
    assert importer.merge(ours, base, base) == (ours, 0, [])


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                           "-c", "core.autocrlf=false", *args], capture_output=True, check=True).stdout.decode("utf-8")


def put(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8-sig" if rel.endswith(".ps1") else "utf-8"))


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "x")


def importing(base):
    """A small Korean kit and a small English repository: first import, changes on both sides, then everything that has to stop."""
    kor, eng, said = base / "kor", base / "eng", []
    for root in (kor, eng):
        root.mkdir()
        git(root, "init", "-q")
    # line ends as in the real repositories, whatever this PC's git is set to
    for root in (kor, eng):
        git(root, "config", "core.autocrlf", "false")
    content = 'TOOLS = {"a.exe": ("https://example.invalid/%s", "00")}\n'
    script = ("# " + KO + '\r\nfunction Tr([string]$ko, [string]$en) { $ko }\r\n$a = 1\r\nWrite-Host (Tr "' + KO + '" "first text")\r\n$b = 2\r\n'
              '$c = 3\r\nInvoke-Update "x"\r\n$d = 4\r\n$e = 5\r\n')
    put(kor, {"Start.cmd": f"@echo off\r\nrem {KO}\r\necho one\r\necho two\r\necho three\r\n", "\uc9c4\ub2e8.cmd": "@echo off\r\n",
              "VERSION": "1.0.0\n", "README.md": KO, "docs/a.md": KO, "tools/x.py": "bad = 1\n", "_kit/kit/a.ps1": script,
              "_kit/kit/update.ps1": KO, "_kit/kit/common.ps1": "$x = 1\r\n", "_b/tools/content.py": content % 1, "_b/tools/old.py": "x = 1\n",
              "_b/tools/kitlang.py": "T = 1\n", "_b/a.dll": b"MZ1", "_b/content/a.json": '{\r\n "ko": "' + KO + '",\r\n "en": "a"\r\n}\r\n'})
    commit(kor)
    put(eng, {"README.md": "ours", "NAME.txt": "FILE=x\n", "_downloads/PUT_FILES_HERE.txt": "", ".gitattributes": "* -text\n"})
    (eng / "tools").mkdir()
    commit(eng)

    def go(**more):
        said.clear()
        return importer.run(kor, root=eng, show=said.append, **more)

    def read(rel):
        return (eng / rel).read_bytes().decode("utf-8-sig")

    assert go() == 0
    files = {x for x in git(eng, "ls-files", "--others").split("\n") if x}
    assert files == {"Start.cmd", "Diagnose.cmd", "VERSION", "_kit/kit/a.ps1", "_kit/kit/common.ps1", "_b/tools/content.py", "_b/tools/old.py",
                     "_b/a.dll", "_b/content/a.json", "tools/imported_from.json"}, files
    assert read("_kit/kit/a.ps1") == '$a = 1\r\nWrite-Host "first text"\r\n$b = 2\r\n$c = 3\r\nInvoke-Update "x"\r\n$d = 4\r\n$e = 5\r\n', read("_kit/kit/a.ps1")
    assert (eng / "_kit/kit/a.ps1").read_bytes().startswith(b"\xef\xbb\xbf")
    assert read("Start.cmd") == "@echo off\r\necho one\r\necho two\r\necho three\r\n" and read("_b/content/a.json") == '{\r\n "en": "a"\r\n}\r\n'
    assert "example.invalid/1" in read("_downloads/PUT_FILES_HERE.txt")
    fails(go, "uncommitted changes")
    commit(eng)
    assert go() == 0 and "  nothing to change" in said and not git(eng, "status", "--porcelain")

    # this edition goes its own way, the Korean kit gets fixes
    put(eng, {"_kit/kit/a.ps1": read("_kit/kit/a.ps1").replace('Invoke-Update "x"\r\n', ""), "Start.cmd": read("Start.cmd").replace("three", "3")})
    commit(eng)
    put(kor, {"_kit/kit/a.ps1": script.replace("first text", "better text").replace('Invoke-Update "x"', 'Invoke-Update "y"').replace("$e = 5", "$e = 6"),
              "Start.cmd": f"@echo off\r\nrem {KO} {KO}\r\necho 1\r\necho two\r\necho three\r\n", "VERSION": "1.0.1\n", "README.md": KO * 2,
              "_b/tools/content.py": content % 2, "_b/a.dll": b"MZ2", "_b/tools/new.py": f'print(T("{KO}", "new"))\n'})
    git(kor, "rm", "-q", "_b/tools/old.py")
    commit(kor)
    assert go() == 0, said
    assert read("_kit/kit/a.ps1") == '$a = 1\r\nWrite-Host "better text"\r\n$b = 2\r\n$c = 3\r\n$d = 4\r\n$e = 6\r\n'
    assert read("Start.cmd") == "@echo off\r\necho 1\r\necho two\r\necho 3\r\n" and read("VERSION").strip() == "1.0.1"
    assert read("_b/tools/new.py") == 'print("new")\n' and (eng / "_b/a.dll").read_bytes() == b"MZ2" and not (eng / "_b/tools/old.py").exists()
    assert "example.invalid/2" in read("_downloads/PUT_FILES_HERE.txt") and read("README.md") == "ours" and not (eng / "docs").exists()
    assert '              Invoke-Update "y"' in said, said
    commit(eng)

    # texts without English: nothing is written
    put(kor, {"_b/tools/new.py": f'print(T("{KO}"))\n', "VERSION": "1.0.2\n"})
    commit(kor)
    fails(go, "no English text", "_b/tools/new.py:1")
    assert not git(eng, "status", "--porcelain")
    # the same line changed on both sides
    put(kor, {"_b/tools/new.py": f'print(T("{KO}", "new"))\n', "Start.cmd": "@echo off\r\necho 1\r\necho two\r\necho III\r\n"})
    commit(kor)
    assert go() == 1 and "<<<<<<< ours\r\necho 3\r\n" in read("Start.cmd"), said
    git(eng, "checkout", "-q", ".")
    assert go(mark=True) == 0 and git(eng, "status", "--porcelain").split() == ["M", "tools/imported_from.json"]
    commit(eng)
    assert go() == 0 and "  nothing to change" in said
    fails(lambda: importer.run(eng, root=eng, ref="nothing"), "git rev-parse")
    fails(lambda: importer.run(base, root=eng), "git rev-parse")


def broken(out, base):
    """Anything that must not ship stops the build with file:line."""
    cases = [("_b/selftest.py", f"\nx = '{KO}'\n", ": Korean"), ("_kit/kit/stop.ps1", f"\r\n# {ZH}\r\n", ": Korean"),
             ("_b/stub/routes.json", '\n{"__raw_hex": "' + ZH.encode().hex() + '"}', "hex body"), ("_b/content/packs.json", '\n"\\uc784\\uc2dc"', "escaped"),
             ("_b/tools/motion.py", "\nimport urllib.request\n", "network client"), ("_b/tools/rsz_save.py", "\nnot_defined()\n", "undefined name not_defined"),
             ("_kit/kit/start.ps1", "\r\nGet-UpdateInfo\r\n", "unknown command Get-UpdateInfo"), ("_kit/kit/mode.ps1", "\r\nif (\r\n", "does not parse"),
             ("README.md", "\n[a](docs/none.png) [b](#no-such-part)\n", "docs/none.png is not in the package"),
             ("THIRD_PARTY_NOTICES.md", "\n[b](#no-such-part)\n", "no heading for the link #no-such-part"),
             ("Start.cmd", "\r\ngoto nowhere\r\n", "goto nowhere has no label"), ("_b/stub/bind.conf", "\n<<<<<<< ours\n", "unfinished merge")]
    copy = base / "broken"
    shutil.copytree(out, copy)
    for rel, extra, _ in cases:
        with open(copy / rel, "ab") as f:
            f.write(extra.encode("utf-8"))
    (copy / (KO + ".txt")).write_text("x", encoding="utf-8")
    (copy / "_runtime/python").mkdir(parents=True)
    with zipfile.ZipFile(copy / "_runtime/python/python313.zip", "w") as z:
        z.writestr("os.pyc", b"")
    found = check.problems(copy)
    for rel, _, why in cases:
        assert any(x.startswith(rel + ":") and why in x for x in found), (rel, why, found)
    assert any("file name is not ASCII" in x for x in found) and "_runtime/python/python313.zip: archive inside the package" in found


def documents(base):
    """Unfilled places are found, picture sources stay out of the ZIP."""
    page = base / "page"
    put(page, {"README.md": "a\n{{REPO_LINK}}/x\n", "tools/a": "", "docs/images/src/a.js": "x"})
    git(page, "init", "-q")
    leave, build_release.LEAVE_OUT = build_release.LEAVE_OUT, ["tools/*", "docs/images/src/*"]
    try:
        assert build_release.unfilled(page) == ["README.md:2: {{REPO_LINK}}"] and build_release.kit_files(page) == ["README.md"]
    finally:
        build_release.LEAVE_OUT = leave


def package(out, base):
    files = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert {"_b/steam_input_fix/proxy.c", "_b/texture_close_fix/offline_lab_f62.c"} <= files, "the README links to the DLL sources"
    assert {"Start.cmd", "Diagnose.cmd", "NAME.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "VERSION", build_release.NOTE} <= files
    gone = ("tools/imported_from", "tools/check", "tests/", ".git", "NEXUS_PAGE", "update.ps1", "steam.ps1", "crash_relay", "steam_emu", "kitlang", "lang.txt",
            "docs/images/src/", "dist/")
    assert not [f for f in files for g in gone if g in f], files
    licence = (out / "LICENSE").read_text(encoding="utf-8")
    assert "OranImp" in licence and "Mino7406" in licence
    for f in files:
        data = (out / f).read_bytes()
        if f.endswith((".cmd", ".ps1", ".txt")):
            assert data.count(b"\n") == data.count(b"\r\n"), f + " needs CRLF"
    target, folder = base / "test.zip", build_release.name("FILE")
    build_release.write_zip(out, target, folder)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None and {n.split("/")[0] for n in z.namelist()} == {folder} and len(z.namelist()) == len(files)


def server(out, base):
    """The bundled Python makes certificates, serves on 127.0.0.1, passes the kit's own self test and answers the consent flow over HTTPS."""
    kit = base / "server kit"                   # a space in the path, like many user folders
    shutil.copytree(out, kit)
    build_release.write_python(kit, BUNDLE)
    python = str(kit / "_runtime/python/python.exe")
    notices = (kit / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert all(f"### {n} " in notices for n in ("msgpack", "h2", "hpack", "hyperframe", "cryptography", "cffi", "pycparser"))
    assert not check.problems(kit)
    # settings of another Python on the PC do not reach the bundled one when a menu script starts it
    (base / "other").mkdir()
    (base / "other/msgpack.py").write_text("", encoding="utf-8")
    (base / "ask.ps1").write_text(f". '{kit}\\_kit\\kit\\common.ps1'\n& (Get-PythonExe) -B -c 'import msgpack; print(msgpack.__file__)'\n", encoding="utf-8-sig")
    done = subprocess.run([*kit_test.PS, str(base / "ask.ps1")], capture_output=True, timeout=60,
                          env=dict(os.environ, PYTHONHOME=str(base / "none"), PYTHONPATH=str(base / "other")))
    assert "site-packages\\msgpack\\__init__.py" in done.stdout.decode("utf-8"), done
    made = subprocess.run([python, "-B", str(kit / "_b/certs/make_certs.py")], capture_output=True, timeout=120)
    assert made.returncode == 0 and not check.CJK.search(made.stdout.decode("utf-8")), made
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = base / "server.log"
    with log.open("wb") as f:
        process = subprocess.Popen([python, "-B", "-X", "utf8", str(kit / "_b/stub/stub_server.py"), "--host", "127.0.0.1", "--port", str(port)],
                                   stdout=f, stderr=subprocess.STDOUT)
    try:
        for _ in range(50):
            if b"listening on" in log.read_bytes() or process.poll() is not None:
                break
            time.sleep(0.2)
        done = subprocess.run([python, "-B", "-X", "utf8", str(kit / "_b/selftest.py"), "--host", "127.0.0.1", "--port", str(port)],
                              capture_output=True, timeout=60)
        text = done.stdout.decode("utf-8")
        assert done.returncode == 0 and "RESULT: PASS" in text, (text, done.stderr, log.read_text(encoding="utf-8"))
        trust = ssl.create_default_context(cafile=str(kit / "_b/certs/ca/rootCA.crt"))

        def ask(host, path):
            with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, trust.wrap_socket(raw, server_hostname=host) as tls:
                tls.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                answer = http.client.HTTPResponse(tls)
                answer.begin()
                return answer.status, answer.read()

        for language, land in kit_test.LOCALES:
            kit_test.consent_flow(ask, language, land)
    finally:
        process.terminate()
        process.wait(10)
    text += log.read_text(encoding="utf-8")
    assert not check.CJK.search(text) and "certificates loaded" in text


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    record = json.loads((ROOT / importer.RECORD).read_text(encoding="utf-8"))
    assert record["version"] and len(record["files"]) > 80
    ready = BUNDLE.is_dir() and not build_release.bundle_state(BUNDLE)[1]
    with tempfile.TemporaryDirectory(prefix="tools-test-", ignore_cleanup_errors=True) as folder:
        base = Path(folder)
        documents(base)                         # before the threads: it swaps a list of build_release
        (base / "i").mkdir()
        with ThreadPoolExecutor(4) as pool:
            first = {"conversion": pool.submit(conversion), "merge": pool.submit(merging), "import": pool.submit(importing, base / "i")}
            out = base / "out"
            out.mkdir()
            missing, _ = build_release.build(out)
            jobs = {**first, "package": pool.submit(package, out, base), "checks": pool.submit(broken, out, base)}
            if ready:
                jobs["bundled Python and local server"] = pool.submit(server, out, base)
            for label, job in jobs.items():
                job.result()
                print("ok  " + label)
    print("PASS tools" + ("" if ready else "  (skipped: bundled Python and local server, no files in tools/_bundle)")
          + (f"  (documents: {', '.join(missing)})" if missing else ""))


if __name__ == "__main__":
    main()
