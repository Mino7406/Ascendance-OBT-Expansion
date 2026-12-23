"""Test the kit files of this repository. Nothing is installed or downloaded; hosts, certificates, the game and saves stay as they are.

python -B tests/kit_test.py
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_release  # noqa: E402
import check  # noqa: E402

PS = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
PRODUCT = "EAR-BX-WW"
CONSENT, TEXTS = "mtm.rebe.capcom.com", "hjm.rebe.capcom.com"
# The first one is what the stored answers are for, then English elsewhere, other game languages and unusual spellings
LOCALES = [("en", "US"), ("en", "GB"), ("en", "CA"), ("en", "AU"), ("de", "DE"), ("ja", "JP"), ("fr", "FR"), ("pt-br", "BR"),
           ("es-419", "MX"), ("ko", "KR"), ("zh-hans", "CN"), ("zh-hant", "TW"), ("en-us", "US"), ("EN", "us")]


def fails(call, *parts):
    try:
        call()
    except ValueError as error:
        assert all(p in str(error) for p in parts), (parts, str(error))
        return
    raise AssertionError(("no error", parts))


def load(name, path, **modules):
    """Import one script of the kit without its neighbours staying in sys.modules."""
    old = {k: sys.modules.get(k) for k in modules}
    sys.modules.update(modules)
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(path.parent))
        for k, v in old.items():
            sys.modules.pop(k, None)
            if v is not None:
                sys.modules[k] = v
        for k in ("ws_frame", "motion"):
            sys.modules.pop(k, None)


def server_code(folder=ROOT):
    pack = types.ModuleType("msgpack")          # the consent answers are JSON, so the test needs no packages
    pack.packb = lambda *a, **k: b""
    pack.unpackb = lambda *a, **k: None
    module = load("stub_server_test", folder / "_b/stub/stub_server.py", msgpack=pack)
    module.log = lambda text: None
    return module


def english_only():
    """No Korean, Chinese or Japanese in any file of the repository, maintainer tools and tests included."""
    files = build_release.git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    for rel in (f for f in files if f and (ROOT / f).is_file()):
        assert rel.isascii(), rel
        if Path(rel).suffix.lower() in check.BINARY:
            continue
        text = (ROOT / rel).read_text(encoding="utf-8-sig")
        found = [n for n, line in enumerate(text.split("\n"), 1) if check.CJK.search(line)]
        assert not found, f"{rel}:{found[0]}: Korean, Chinese or Japanese text"


def one_name(base):
    """The name is written in NAME.txt only, and the menu and the scripts follow a change of it."""
    short, file = build_release.name("SHORT"), build_release.name("FILE")
    assert build_release.name("TITLE").startswith(short)
    for rel in build_release.kit_files():
        if rel.endswith((".cmd", ".ps1", ".py", ".json", ".conf", ".lua")):
            text = (ROOT / rel).read_text(encoding="utf-8-sig")
            assert short not in text and file not in text, rel + " has the name of the kit, it should read NAME.txt"
    kit = base / "some & other folder"
    shutil.copytree(ROOT / "_kit", kit / "_kit")
    (kit / "_b/stub").mkdir(parents=True)
    (kit / "VERSION").write_bytes(b"9.8.7\r\n")
    (kit / "NAME.txt").write_bytes((ROOT / "NAME.txt").read_bytes().replace(short.encode(), b"Other Name").replace(file.encode(), b"Other-Name"))
    lines = (ROOT / "Start.cmd").read_text(encoding="utf-8").split("\n")
    first = next(i for i, x in enumerate(lines) if x.startswith('set "KITNAME='))
    banner = lines[lines.index(":banner") + 1:lines.index(":quickstatus")]
    run = ["@echo off", "setlocal DisableDelayedExpansion", 'set "CORE=%~dp0_b"', *lines[first:first + 3], *banner]
    (kit / "banner.cmd").write_bytes("\r\n".join(run).encode())
    done = subprocess.run([os.environ["ComSpec"], "/d", "/c", ".\\banner.cmd"], cwd=kit, capture_output=True, timeout=60)
    assert b"  Other Name  v9.8.7\r\n" in done.stdout and not done.stderr, done
    (kit / "name.ps1").write_text(". .\\_kit\\kit\\common.ps1\n(Get-KitName) + '|' + (Get-KitName FILE) + '|' + (Get-KitVersion)\n", encoding="utf-8")
    done = subprocess.run([*PS, "name.ps1"], cwd=kit, capture_output=True, timeout=60)
    assert done.stdout.decode().strip().endswith("Other Name|Other-Name|9.8.7"), done


def menus():
    assert (ROOT / "Start.cmd").read_bytes() == (ROOT / "_kit/Start.cmd").read_bytes()
    text = (ROOT / "Start.cmd").read_text(encoding="utf-8")
    main, advanced = text[text.index("\n:menu\n"):text.index("\n:advanced\n")], text[text.index("\n:advanced\n"):text.index("\n:guardnote\n")]
    assert [re.findall(r"(?m)^echo .*?\[(.)\]  ", part) for part in (main, advanced)] == [list("123+45C679"), list("13450")]
    jump = re.compile(r'if (?:/i )?"%SEL%"=="(.)" goto (\w+)')
    assert dict(jump.findall(main)) == {"+": "do_content", "C": "do_camps", "1": "do_install", "2": "do_start", "3": "do_stop",
                                        "4": "do_betasave", "5": "do_mainsave", "6": "do_mode", "7": "do_uninstall", "9": "advanced"}
    assert dict(jump.findall(advanced)) == {"1": "do_status", "3": "do_time", "4": "do_logs", "5": "do_crashlog"}


def consent_flow(ask, language, land):
    """The requests between the start of the game and the login, for one game language and country.
    ask(host, path) -> (status, body). Every answer has to name the language and country that were asked for."""
    where = (language, land)

    def get(host, path):
        status, body = ask(host, path)
        assert status == 200, (where, path, status)
        assert body.decode("utf-8").isascii(), (where, path, body)
        return json.loads(body)

    countries = get(CONSENT, f"/v1/consent/countries/{language}")
    codes = [c["country_code"] for c in countries["countries"]]
    assert countries["language"] == language and codes[0] == "US" and {"GB", "CA", "AU", "DE", "JP"} <= set(codes)
    assert len(codes) == len(set(codes)) and all(c["country_name"] for c in countries["countries"])
    rule = get(CONSENT, f"/v1/consent/restrictions/{land}")
    assert rule["country"] == land and rule["needs_verification"] is False and rule["needs_age_confirmation"] is False
    assert get(CONSENT, "/v1/consent/restrictions/") == {"country_code": "US", "language": "en", "restrictions": []}
    for path in (f"{PRODUCT}/{land}/{language}/over", f"{PRODUCT}/{language}/over", f"{PRODUCT}/{land}/{language}/over?x=1"):
        terms = get(CONSENT, "/v1/consent/documents/" + path)
        assert terms["language"] == language and terms["documents"], (where, terms)
        for doc in terms["documents"]:
            host, _, rest = doc["content_url"].removeprefix("https://").partition("/")
            assert host == TEXTS and rest == f"consents/{PRODUCT}/{doc['consent_type']}/{doc['consent_version']}/{language}.json", doc
            text = get(host, "/" + rest)
            assert text["language"] == language and text["title"] and len(text["body"]) > 100
            assert text["consent_type"] == doc["consent_type"] and text["consent_version"] == doc["consent_version"]


def consents():
    stub = server_code()

    def ask(host, path):
        spec = stub.find_route(host, "GET", path)
        return spec.get("status", 200), stub.build_body(spec["body"], spec["content_type"])

    for language, land in LOCALES:
        consent_flow(ask, language, land)
    stored = json.dumps(stub.load_routes())
    assert '"language": "en"' in stored and "GB/en" not in stored           # the stored answers were not changed by the requests
    # nothing outside the consent paths is touched, and nothing in the other answers depends on a language or country
    for host, paths in stub.load_routes().items():
        for path, methods in paths.items():
            if "consent" in path:
                continue
            assert stub._consent_route(host, "GET", path) is None
            for method, spec in methods.items():
                assert "*" in path or stub.find_route(host, method, path) is spec, path
                body = spec.get("body") or {}
                raw = bytes.fromhex(body["__raw_hex"]) if "__raw_hex" in body else json.dumps(body).encode()
                assert not re.search(rb"zh-hans|zh-hant|[^A-Za-z](?:CN|KR)[^A-Za-z]|[Ll]anguage|[Cc]ountry", raw), path


def packs():
    """Every pack is complete, and its mission texts are the beta's own files with all of their languages."""
    data, texts = ROOT / "_b/content", 0
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()                     # noqa: E731
    for name in json.loads((data / "packs.json").read_text(encoding="utf-8")):
        pack = json.loads((data / (name + ".json")).read_text(encoding="utf-8"))
        assert pack["name"].keys() == {"en"} and pack["name"]["en"], name
        assert digest(data / (name + ".delta")) == pack["delta_sha"], name
        for script in pack["scripts"]:
            source = data / (script.get("source") or Path(script["path"]).name)
            assert digest(source) == script["sha"], (name, source.name)
        for item in pack["files"]:
            assert not re.search(r"\.(?:en|ko|ja|zhcn|zhtw|zh-hans|zh-hant)$", item["path"].lower()), item["path"]
            if ".msg." in item["path"]:
                (source,), texts = item["sources"], texts + 1
                assert source["game"] == "beta" and source["sha"] == item["sha"] and "delta" not in item, item
    assert texts == 5


def downloads(base):
    """[+] takes the two official files from _downloads only when their SHA-256 is right."""
    assert (ROOT / build_release.NOTE).read_text(encoding="utf-8") == build_release.downloads_note()
    tool = load("content_kit_test", ROOT / "_b/tools/content.py")
    tool.DOWNLOADS, tool.CACHE = base / "dl", base / "cache"
    tool.TOOLS = {"ree-pak-cli.exe": ("https://example.invalid/a", tool.sha(b"exe")), "REFramework.zip": ("https://example.invalid/b", tool.sha(b"zip"))}
    fails(tool.need_downloads, "Two official files", "https://example.invalid/a", "https://example.invalid/b", str(base / "dl" / "REFramework.zip"))
    tool.DOWNLOADS.mkdir()
    (tool.DOWNLOADS / "ree-pak-cli.exe").write_bytes(b"other version")
    fails(tool.need_downloads, "another version")
    (tool.DOWNLOADS / "ree-pak-cli.exe").write_bytes(b"exe")
    fails(lambda: tool.tool("REFramework.zip"), "One more official file", "example.invalid/b")
    (tool.DOWNLOADS / "REFramework (1).zip").write_bytes(b"zip")
    tool.need_downloads()
    assert tool.tool("REFramework.zip").read_bytes() == b"zip" and tool.tool("ree-pak-cli.exe").read_bytes() == b"exe"
    shutil.rmtree(tool.DOWNLOADS)
    tool.need_downloads()                       # kept in the cache


def fake_game(base):
    """A made-up game folder after a crash: only the files crashlog.ps1 reads."""
    user, pc = os.environ.get("USERNAME", "someone"), os.environ.get("COMPUTERNAME", "SOMEPC")
    game = base / "game"
    files = {
        "re2_framework_log.prev.txt": "\n".join([
            "[2026-12-22 11:46:46.389] [REFramework] [info] Game Module Addr: 7ff7632f0000",
            "[2026-12-22 11:46:46.389] [REFramework] [info] Game Module Size: 16c19000",
            f"[2026-12-22 11:46:47.000] [REFramework] [info] loading C:\\Users\\{user}\\AppData\\x.txt for {user} on {pc}",
            "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabF62] result=1 fixed",
            "[2026-12-22 11:58:26.814] [REFramework] [info] [SizeSeed] mission 109004 enemy[330] em 128 size=100",
            "[2026-12-22 11:58:31.899] [REFramework] [error] Exception occurred: c0000005",
            "[2026-12-22 11:58:31.899] [REFramework] [error] RIP (exception record): 7ff764340da8"]) + "\n",
        "re2_framework_log.txt": "[info] next run\n",
        "reframework_crash.dmp": "MDMP",
        "CrashReport/2026_1222_1158/CrashReport.txt": f"user {user}\npc {pc}\n",
        "CrashReport/2026_1222_1158/DxDiag.txt": "private",
        "reframework/data/offline_lab_quests/arkveld.json": '{"missions": [109011, 109004]}',
        "natives/a.user.3": "abc",
        "_offline_lab_content/installed.json": json.dumps({"natives/a.user.3": {"original": None, "sha": hashlib.sha256(b"abc").hexdigest()}}),
        "_offline_lab_content/options.json": '{"optional": []}',
    }
    for rel, text in files.items():
        (game / rel).parent.mkdir(parents=True, exist_ok=True)
        (game / rel).write_text(text, encoding="utf-8", newline="\n")
    return game, user, pc


def scripts(base):
    """The scripts that only read: the quick status of the menu, and the crash logs of a made-up game folder."""
    kit = base / "kit"
    build_release.stage(kit)                    # a copy, so no check time or log is written into the repository
    done = subprocess.run([*PS, str(kit / "_kit/kit/status.ps1"), "-Quick"], capture_output=True, timeout=120)
    assert [x.split("=")[0] for x in done.stdout.decode("utf-8").splitlines() if x] == ["STUB", "HOSTS", "CA", "MODE"], done
    game, user, pc = fake_game(base)
    desk = base / "desk \ud14c\uc2a4\ud2b8"
    desk.mkdir()
    done = subprocess.run([*PS, str(kit / "_kit/kit/crashlog.ps1"), "-GameDir", str(game), "-OutDir", str(desk), "-NoExplorer"],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    text, made = done.stdout.decode("utf-8"), list(desk.glob("*.zip"))
    assert done.returncode == 0 and len(made) == 1 and "Nothing was sent" in text, (text, done.stderr)
    assert not check.CJK.search(text.replace(desk.name, "")), text
    # dumps can hold personal data: neither the script nor the README may invite anyone to post the ZIP
    assert "do not post this ZIP publicly" in text and "share this file" not in text, text
    assert "**Do not post this ZIP publicly.**" in (kit / "README.md").read_text(encoding="utf-8")
    with zipfile.ZipFile(made[0]) as z:
        assert sorted(z.namelist()) == ["CrashReport.txt", "installed.json", "options.json", "re2_framework_log.prev.txt",
                                        "re2_framework_log.txt", "reframework_crash.dmp", "summary.txt"], z.namelist()
        summary = z.read("summary.txt").decode("utf-8").splitlines()
        assert {"mission: 109004", "monster: arkveld", "texture close fix: result=1 fixed", "crash: MonsterHunterWilds.exe+0x1050da8"} <= set(summary), summary
        log = z.read("re2_framework_log.prev.txt").decode("utf-8")
        assert user not in log and pc not in log and "<USER> on <PC>" in log, log


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="kit-test-", ignore_cleanup_errors=True) as folder:
        base = Path(folder)
        for x in "nds":
            (base / x).mkdir()
        jobs = {"English only": english_only, "one name": lambda: one_name(base / "n"), "menus": menus, "content packs": packs,
                "status and crash logs": lambda: scripts(base / "s"),
                # one job: both import scripts of the kit, and imports share sys.path
                f"consent flow, {len(LOCALES)} languages and countries; _downloads": lambda: (consents(), downloads(base / "d"))}
        with ThreadPoolExecutor(4) as pool:
            for label, job in [(k, pool.submit(v)) for k, v in jobs.items()]:
                job.result()
                print("ok  " + label)
    print("PASS kit")


if __name__ == "__main__":
    main()
