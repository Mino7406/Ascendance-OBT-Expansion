#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copy a character of the official beta (Steam appid 3065170) into the save the kit uses (appid 2246340). Menu [4].

The kit runs as 2246340, so its save is in another folder, and the game refuses a plain copy because the hunter ID differs
(CSE-00C00-0-0). So the character slots (SS4_data002 to 004Slot.bin) are decrypted, the hunter IDs are replaced with the ones
the local server gives, and the slots are encrypted again into the kit's save folder. The kit's own system file stays.
Saves of the main game (data00-1.bin, data001Slot.bin, SS1_*) are never touched.
"""
import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

import argparse
import glob
import os
import re
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_crypto as sc  # noqa: E402
import rsz_save as rz     # noqa: E402
from layered_looks import move_old_female_looks  # noqa: E402

BETA_APPID = "3065170"
KIT_APPID = "2246340"
SAVE_SUB = os.path.join("remote", "win64_save")
SYSTEM_FILE = "SS4_data00-1.bin"
SLOT_FILES = ["SS4_data002Slot.bin", "SS4_data003Slot.bin", "SS4_data004Slot.bin"]
STEAMID64_BASE = 76561197960265728

KIT_GUID = "c01a3583-9bc7-4495-8e4c-2c271ec723b4"
KIT_SHORT = "DM8T88D9"

FIELD_GUID = 0x043F3BB4
FIELD_SHORT = 0x9806D51D
TYPE_STR = 0x0F


class Fail(Exception):
    pass


def steam_root():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = winreg.QueryValueEx(k, "SteamPath")[0]
            if p and os.path.isdir(p):
                return os.path.normpath(p)
    except OSError:
        pass
    for p in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        if os.path.isdir(p):
            return p
    return None


def most_recent_account(root):
    path = os.path.join(root, "config", "loginusers.vdf")
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    for m in re.finditer(r'"(\d{17})"\s*\{([^}]*)\}', text):
        if re.search(r'"MostRecent"\s*"1"', m.group(2), re.I):
            return str(int(m.group(1)) - STEAMID64_BASE)
    return None


def pick_account(root):
    cands = []
    for d in glob.glob(os.path.join(root, "userdata", "*", BETA_APPID, SAVE_SUB)):
        acc = d.split(os.sep)[-4]
        if acc.isdigit() and any(os.path.exists(os.path.join(d, f)) for f in SLOT_FILES):
            cands.append(acc)
    if not cands:
        raise Fail("Could not find the official beta save (userdata\\<account>\\%s\\remote\\win64_save)" % BETA_APPID)
    if len(cands) == 1:
        return cands[0]
    recent = most_recent_account(root)
    if recent in cands:
        return recent

    def mtime(acc):
        d = os.path.join(root, "userdata", acc, BETA_APPID, SAVE_SUB)
        return max(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d))
    return max(cands, key=mtime)


def emu_target(game):
    if not game:
        return None
    sid_file = os.path.join(game, "steam_settings", "force_steamid.txt")
    if not (os.path.exists(sid_file) and os.path.exists(os.path.join(game, "steam_api64.dll.orig"))):
        return None
    try:
        sid = int(open(sid_file, encoding="utf-8-sig").read().strip())
        appid = open(os.path.join(game, "steam_appid.txt"), encoding="utf-8-sig").read().strip()
    except (OSError, ValueError):
        raise Fail("Could not read the Steam emulator settings (force_steamid.txt / steam_appid.txt)")
    base = os.path.join(os.environ.get("APPDATA", ""), "GSE Saves", appid)
    return os.path.join(base, SAVE_SUB), sid


def ensure_game_closed():
    if os.name != "nt":
        return
    try:
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MonsterHunterWilds.exe", "/NH"],
                             capture_output=True, timeout=20).stdout or b""
    except Exception:
        return
    if b"monsterhunterwilds.exe" in out.lower():
        raise Fail("The game is running. Close it completely and try again (the save was not changed)")


def backup_kit(backup_root, kit_dir):
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = os.path.join(backup_root, "_backup_save", stamp)
    bdir, n = base, 1
    while os.path.exists(bdir):
        n += 1
        bdir = "%s_%d" % (base, n)
    os.makedirs(bdir)
    for p in glob.glob(os.path.join(kit_dir, "SS4_*")):
        if not p.endswith(".tmp"):
            shutil.copy2(p, bdir)
    return bdir


def check_system(kit_dir, kit_sid):
    try:
        sc.decrypt_file(open(os.path.join(kit_dir, SYSTEM_FILE), "rb").read(), kit_sid)
    except sc.InvalidSave as e:
        raise Fail("Kit system file (%s) is damaged or belongs to another account: %s\n  Move that file elsewhere, start the game once with [2] Start to recreate it, then try again." % (SYSTEM_FILE, e))


GLAIVE_WEAPON = 0x0D
GLAIVE_TYPE = 10
KINSECT_CAT = 0x25
ENTRY_BASE = 20000


def fix_glaive_links(equip):
    box = equip.arr("_EquipBox")["vals"]
    kin = [i for i, e in enumerate(box) if e[1].int("Category_Gender") == KINSECT_CAT]
    if not kin:
        return 0
    by_entry = {}
    for i in kin:
        by_entry.setdefault(box[i][1].int("EntryNum"), i)
    fixed = 0
    for e in box:
        c = e[1]
        if c.int("Category_Gender") != GLAIVE_WEAPON or c.int("FreeVal0") != GLAIVE_TYPE:
            continue
        ref = c.int("FreeVal3")
        if ref < len(box) and box[ref][1].int("Category_Gender") == KINSECT_CAT:
            continue
        target = by_entry.get(ENTRY_BASE + ref, kin[0])
        c.set_int("FreeVal3", target)
        fixed += 1
    return fixed


def fix_glaives_in_plain(plain):
    tops, tail = rz.parse_file(plain)
    top = tops[0][1]
    if not top.has("_Equip"):
        return plain, 0
    n = fix_glaive_links(top.cls("_Equip"))
    return (rz.write_file(tops, tail) if n else plain), n


def fix_looks_in_plain(plain):
    tops, tail = rz.parse_file(plain)
    top, rep = tops[0][1], []
    if top.has("_Equip"):
        move_old_female_looks(top.cls("_Equip"), rep)
    return (rz.write_file(tops, tail) if rep else plain), rep


def read_ids(plain):
    try:
        h, t, n = struct.unpack_from("<III", plain, 0x1C)
        if h != FIELD_GUID or t != TYPE_STR:
            raise Fail("Unexpected slot layout (the game version may differ)")
        if n != 36:
            return None
        guid = plain[0x28:0x28 + 72].decode("utf-16le")
        o = 0x28 + 72
        h, t, n = struct.unpack_from("<III", plain, o)
        if h != FIELD_SHORT or t != TYPE_STR or n != 8:
            raise Fail("Unexpected slot layout (hunter ID position)")
        short = plain[o + 12:o + 12 + 16].decode("utf-16le")
        return guid, short
    except (struct.error, UnicodeDecodeError):
        raise Fail("Unexpected slot layout")


def decrypt(path, sid):
    try:
        plain, flavor = sc.decrypt_file(open(path, "rb").read(), sid)
    except sc.InvalidSave as e:
        raise Fail("Could not decrypt %s: %s" % (os.path.basename(path), e))
    return plain, flavor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True, help="Folder to make backups in (_backup_save\\<time> inside it)")
    ap.add_argument("--check", action="store_true", help="Only check, do not move")
    ap.add_argument("--game", help="Game folder (to check whether the Steam emulator is used)")
    ap.add_argument("--steam-root", help="Steam folder override (for testing)")
    a = ap.parse_args()

    root = a.steam_root or steam_root()
    if not root:
        raise Fail("Could not find the Steam install folder")
    acc = pick_account(root)
    sid = STEAMID64_BASE + int(acc)
    beta_dir = os.path.join(root, "userdata", acc, BETA_APPID, SAVE_SUB)
    emu = emu_target(a.game)
    if emu:
        kit_dir, kit_sid = emu
    else:
        kit_dir, kit_sid = os.path.join(root, "userdata", acc, KIT_APPID, SAVE_SUB), sid
    print("Steam account : %s" % acc)
    print("Beta save     : %s" % beta_dir)
    print("Kit save      : %s%s" % (kit_dir, "  (Steam emu)" if emu else ""))

    if not os.path.exists(os.path.join(kit_dir, SYSTEM_FILE)):
        raise Fail("No kit save yet. Start the game once with [2] Start, go to the title screen, quit, then try again.")
    check_system(kit_dir, kit_sid)

    kit_ids = None
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            ids = read_ids(decrypt(p, kit_sid)[0])
            if ids:
                kit_ids = ids
                break
    kit_ids = kit_ids or (KIT_GUID, KIT_SHORT)

    jobs = []
    for f in SLOT_FILES:
        p = os.path.join(beta_dir, f)
        if not os.path.exists(p):
            continue
        plain, flavor = decrypt(p, sid)
        ids = read_ids(plain)
        if not ids:
            continue
        guid, short = ids
        if len(guid) != len(kit_ids[0]) or len(short) != len(kit_ids[1]):
            raise Fail("Hunter ID length differs, cannot replace")
        new = plain
        for old_s, new_s in ((guid, kit_ids[0]), (short, kit_ids[1])):
            new = new.replace(old_s.encode("utf-16le"), new_s.encode("utf-16le"))
        try:
            tops, tail = rz.parse_file(new)
            ok = rz.write_file(tops, tail) == new
        except Exception:
            ok = False
        if not ok:
            raise Fail("Could not read %s (the beta save may be damaged). The kit save is unchanged" % f)
        new, nfix = fix_glaives_in_plain(new)
        if nfix:
            rz.parse_file(new)
            print("Fixed insect glaive kinsect links: %d (they crashed the game when equipped)" % nfix)
        new, looks = fix_looks_in_plain(new)
        for line in looks:
            print(line)
        jobs.append((f, new, flavor, short))
        print("Character     : %s (beta hunter ID %s -> %s)" % (f, short, kit_ids[1]))

    if not jobs:
        raise Fail("No character in the beta save")
    if a.check:
        return 0

    out = []
    for f, plain, flavor, _ in jobs:
        enc = sc.encrypt_file(plain, kit_sid, flavor)
        if sc.decrypt_file(enc, kit_sid)[0] != plain:
            raise Fail("Re-encrypting %s did not verify, stopping (kit save unchanged)" % f)
        out.append((f, enc))

    ensure_game_closed()
    bdir = backup_kit(a.backup_root, kit_dir)
    print("Kit save backup: %s" % bdir)

    for f, enc in out:
        dst = os.path.join(kit_dir, f)
        tmp = dst + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(enc)
        os.replace(tmp, dst)
        print("Written to    : %s" % f)
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Fail as e:
        print("[FAIL] " + str(e))
        rc = 1
    except (EOFError, KeyboardInterrupt):
        print("[STOP] Stopped (the save was not changed)")
        rc = 1
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("[FAIL] Unexpected error: %s: %s (the save was not changed)" % (type(e).__name__, e))
        rc = 1
    raise SystemExit(rc)
