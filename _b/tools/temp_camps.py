#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Set up or remove the temporary camps in the kit character's save. Called by menu [C] (camps.ps1).

  python -B -u _b/tools/temp_camps.py --game "<beta game folder>"            set up (three regions)
  python -B -u _b/tools/temp_camps.py --game "<beta game folder>" --remove   remove all, in every region
  python -B -u _b/tools/temp_camps.py --game "<beta game folder>" --status   only show how many are set per region
All characters are changed unless --slot names one. A backup goes to <kit>/_backup_save/<time> first.
"""
import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

import argparse  # noqa: E402
import glob  # noqa: E402
import os  # noqa: E402
import struct  # noqa: E402
import sys  # noqa: E402

try:
    import save_crypto as sc  # noqa: E402
except ImportError:
    print("[FAIL] Python package (cryptography) is missing. Run [1] Install first (the save was not changed)")
    sys.exit(1)
import rsz_save as rz     # noqa: E402
from beta_save import (Fail, ensure_game_closed, STEAMID64_BASE, SAVE_SUB, SLOT_FILES, SYSTEM_FILE,  # noqa: E402
                       KIT_APPID, BETA_APPID, steam_root, most_recent_account, emu_target, backup_kit,
                       check_system)

POLICY_DEFAULT = "all"
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.dirname(TOOLS_DIR)
KIT_ROOT = os.path.dirname(CORE_DIR) if os.path.basename(CORE_DIR).lower() == "_b" else None
CAMP_CLASS = "app.savedata.cCampSaveDataParam"
BIT_FIELDS = ("SetInfo", "IsBrokenInfo", "IsFindInfo", "SetHistoryInfo")
FACILITY_FIELDS = ("HuntingFacilitySetInfoActivateExEvent", "HuntingFacilitySetInfoCollectItem",
                   "HuntingFacilitySetInfoPlayerBuff")
STAGE_SLOTS = 6
SPOTS_PER_STAGE = 15


class NoSave(Fail):
    pass

MAPS = [
    (0, "Windward Plains", tuple(range(13)), 3),
    (2, "Oilwell Basin", tuple(range(8)), 6),
    (5, "Skybound Eyrie", tuple(range(10)), 5),
]
OTHER_MAPS = [(1, "Scarlet Forest"), (3, "Iceshard Cliffs"),
              (4, "Ruins of Wyveria")]
ALL_MAPS = sorted([m[:2] for m in MAPS] + OTHER_MAPS)
SPOT_MASK = (1 << SPOTS_PER_STAGE) - 1


def repop_index(slot, bit):
    return slot * SPOTS_PER_STAGE + bit


def popcount(x):
    return bin(x & 0xFFFF).count("1")


def facility_bits(cur, slot):
    out = 0
    for f in FACILITY_FIELDS:
        out |= cur[f][slot]
    return out & cur["SetInfo"][slot] & SPOT_MASK


def camp_bits(cur, slot):
    return cur["SetInfo"][slot] & SPOT_MASK & ~facility_bits(cur, slot)


def camp_param(tops):
    top = tops[0][1]
    if top.hash != rz.name_hash("app.savedata.cUserSaveParam"):
        raise Fail("Not a kit character file (main-game save or different layout)")
    want = rz.name_hash(CAMP_CLASS)
    hits = [f[2][1] for f in top.fields if f[2][0] == "cls" and f[2][1].hash == want]
    if len(hits) != 1:
        raise Fail("Could not find the camp save data (unexpected save layout)")
    return top, hits[0]


def read_arrays(c):
    out = {}
    for name, n in [(f, STAGE_SLOTS) for f in BIT_FIELDS + FACILITY_FIELDS] + [("RepopTime", STAGE_SLOTS * SPOTS_PER_STAGE)]:
        try:
            a = c.arr(name)
        except KeyError:
            raise Fail("Camp value %s is missing (unexpected save layout)" % name)
        vals = rz.arr_ints(a)
        if a["ms"] != 2 or len(vals) != n:
            raise Fail("Camp value %s has an unexpected layout (size %d, length %d)" % (name, a["ms"], len(vals)))
        out[name] = vals
    return out


def write_arrays(c, vals):
    for name, v in vals.items():
        rz.set_arr_ints(c.arr(name), v)


def plan(cur, policy):
    new = {k: list(v) for k, v in cur.items()}
    rep = []
    for slot, name, spots, cap in MAPS:
        set_now = new["SetInfo"][slot]
        before = popcount(set_now & ~new["IsBrokenInfo"][slot])
        chosen = [b for b in spots if set_now >> b & 1]
        if policy == "all":
            chosen = list(spots)
        else:
            n = popcount(set_now)
            for b in spots:
                if n >= cap:
                    break
                if not set_now >> b & 1:
                    chosen.append(b)
                    n += 1
        for b in chosen:
            m = 1 << b
            new["SetInfo"][slot] |= m
            new["IsFindInfo"][slot] |= m
            new["SetHistoryInfo"][slot] |= m
            new["IsBrokenInfo"][slot] &= ~m & 0xFFFF
            new["RepopTime"][repop_index(slot, b)] = 0
        after = popcount(new["SetInfo"][slot] & ~new["IsBrokenInfo"][slot])
        if policy == "all":
            rep.append("%s: camps set %d -> %d (spots %d)" % (name, before, after, len(spots)))
        else:
            over = "  <- over the limit" if after > cap else ""
            rep.append("%s: camps set %d -> %d (beta limit %d, spots %d)%s"
                       % (name, before, after, cap, len(spots), over))
    return new, rep


def plan_remove(cur):
    new = {k: list(v) for k, v in cur.items()}
    rep = []
    for slot, name in ALL_MAPS:
        camps, fac = camp_bits(cur, slot), facility_bits(cur, slot)
        new["SetInfo"][slot] &= ~camps & 0xFFFF
        new["IsBrokenInfo"][slot] &= ~camps & 0xFFFF
        for b in range(SPOTS_PER_STAGE):
            if camps >> b & 1:
                new["RepopTime"][repop_index(slot, b)] = 0
        if camps:
            broken = popcount(camps & cur["IsBrokenInfo"][slot])
            rep.append("%s: temporary camps removed: %d%s"
                       % (name, popcount(camps), " (broken: %d)" % broken if broken else ""))
        if fac:
            rep.append("%s: hunting facilities kept (not camps): %d" % (name, popcount(fac)))
    if not any(camp_bits(cur, m[0]) for m in ALL_MAPS):
        rep.append("No temporary camps are set")
    return new, rep


def status_text(cur):
    main_slots = {m[0] for m in MAPS}
    parts = []
    for slot, name in ALL_MAPS:
        camps, fac = camp_bits(cur, slot), facility_bits(cur, slot)
        if not camps and not fac and slot not in main_slots:
            continue
        t = "%s %d" % (name, popcount(camps))
        extra = []
        if camps & cur["IsBrokenInfo"][slot]:
            extra.append("broken %d" % popcount(camps & cur["IsBrokenInfo"][slot]))
        if fac:
            extra.append("facilities %d" % popcount(fac))
        parts.append(t + (" (%s)" % ", ".join(extra) if extra else ""))
    return " / ".join(parts)


def peek(plain):
    def one(field, cls):
        key = rz.name_hash(field).to_bytes(4, "little") + rz.CLASS.to_bytes(4, "little", signed=True)
        want, hits, i = rz.name_hash(cls), [], plain.find(key)
        while i >= 0:
            if int.from_bytes(plain[i + 12:i + 16], "little") == want:
                hits.append(i + 8)
            i = plain.find(key, i + 1)
        if len(hits) != 1:
            raise ValueError(field)
        r = rz._R(plain)
        r.p = hits[0]
        return rz._read_class(r)
    try:
        r = rz._R(plain)
        r.p = 4
        n, h = r.u32(), r.u32()
        head = {}
        for _ in range(min(n, 3)):                            # Active, ..., HunterShortId
            fh, t = r.u32(), r.i32()
            head[fh] = rz._read_value(r, t)
            r.align(4)
        if h != rz.name_hash("app.savedata.cUserSaveParam"):
            raise ValueError("class")
        if int.from_bytes(head[rz.name_hash("Active")][2], "little") != 1:
            return False, "", None
        short = head[rz.name_hash("HunterShortId")][1].decode("utf-16le")
        name = "%s (%s)" % (one("_BasicData", "app.savedata.cBasicParam").str("CharName"), short)
        return True, name, read_arrays(one("_Camp", CAMP_CLASS))
    except (ValueError, KeyError, IndexError, TypeError, UnicodeDecodeError, struct.error):
        active, name = describe(plain)
        return active, name, read_arrays(camp_param(rz.parse_file(plain)[0])[1]) if active else None


def apply(plain, planner):
    tops, tail = rz.parse_file(plain)
    if rz.write_file(tops, tail) != plain:
        raise Fail("Could not rewrite the save unchanged (different layout). Not changing it")
    c = camp_param(tops)[1]
    cur = read_arrays(c)
    new, rep = planner(cur)
    if new == cur:
        return plain, rep, False
    write_arrays(c, new)
    out = rz.write_file(tops, tail)
    del tops, c
    tops2, tail2 = rz.parse_file(out)
    _, c2 = camp_param(tops2)
    if read_arrays(c2) != new or len(out) != len(plain):
        raise Fail("The changed camp values did not read back correctly. Not changing it")
    write_arrays(c2, cur)
    if rz.write_file(tops2, tail2) != plain:
        raise Fail("Something other than the camp values changed. Not changing it")
    return out, rep, True


def encrypt_checked(out, sid, flavor):
    enc = sc.encrypt_file(out, sid, flavor)
    if sc.decrypt_file(enc, sid)[0] != out:
        raise Fail("Re-encryption did not verify, stopping (the save is unchanged)")
    return enc


def read_slot(path, sid):
    name = os.path.basename(path)
    if name not in SLOT_FILES:
        raise Fail("Safety check: will not open %s, which is not a kit character file" % name)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        return sc.decrypt_file(raw, sid)
    except sc.InvalidSave as e:
        raise Fail("Could not decrypt %s: %s" % (name, e))


def write_kit_slot(kit_dir, fname, data):
    if fname not in SLOT_FILES or not fname.startswith("SS4_"):
        raise Fail("Safety check: will not write to %s, which is not a kit character file" % fname)
    dst = os.path.join(kit_dir, fname)
    tmp = dst + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dst)


def describe(plain):
    top = rz.parse_file(plain)[0][0][1]
    if top.hash != rz.name_hash("app.savedata.cUserSaveParam") or not top.has("Active") or top.int("Active") != 1:
        return False, ""
    try:
        return True, "%s (%s)" % (top.cls("_BasicData").str("CharName"), top.str("HunterShortId"))
    except (KeyError, UnicodeDecodeError):
        return True, "?"


def choose(title, items):
    if len(items) == 1:
        return items[0][0]
    print(title)
    for i, (_, desc) in enumerate(items, 1):
        print("  [%d] %s" % (i, desc))
    while True:
        s = input("  Choose a number: ").strip()
        if s.isdigit() and 1 <= int(s) <= len(items):
            return items[int(s) - 1][0]


def pick_kit_account(root, appid, ask=True):
    cands = [d.split(os.sep)[-4] for d in glob.glob(os.path.join(root, "userdata", "*", appid, SAVE_SUB))
             if os.path.exists(os.path.join(d, SYSTEM_FILE))]
    cands = [c for c in cands if c.isdigit()]
    if not cands:
        raise NoSave("No kit save yet. Start the game once with [2] Start and make a character, then try again.")
    if len(cands) == 1:
        return cands[0]
    recent = most_recent_account(root)
    if recent not in cands and not ask:
        raise Fail("Several Steam accounts have a kit save, so it is unclear which one to show")
    return recent if recent in cands else choose("There are several Steam accounts with a kit save.", [(c, c) for c in cands])


def launch_pref():
    if not KIT_ROOT:
        return "direct"
    try:
        with open(os.path.join(CORE_DIR, "launch_mode.txt"), encoding="utf-8-sig") as fh:
            v = fh.read().strip().lower()
    except OSError:
        return "direct"
    return v if v in ("steam", "shortcut") else "direct"


def planner_of(a):
    return plan_remove if a.remove else (lambda cur: plan(cur, a.policy))


def run_test(a):
    src, dst = os.path.abspath(a.test_in), os.path.abspath(a.test_out)
    if os.path.exists(dst):
        raise Fail("Test output already exists: %s" % dst)
    if os.path.basename(os.path.dirname(dst)).lower() == "win64_save" or os.sep + "userdata" + os.sep in dst.lower():
        raise Fail("Safety check: will not write test output into a save folder")
    plain, flavor = read_slot(src, a.sid)
    out, rep, changed = apply(plain, planner_of(a))
    for line in rep:
        print("  - " + line)
    if not changed:
        print("Nothing changed")
        return 0
    enc = encrypt_checked(out, a.sid, flavor)
    with open(dst, "wb") as fh:
        fh.write(enc)
    back, _ = sc.decrypt_file(open(dst, "rb").read(), a.sid)
    if back != out:
        raise Fail("The written file did not read back correctly")
    print("Test output  : %s" % dst)
    return 0


def show_status(kit_dir, kit_sid, over_limit=False):
    n, over = 0, False
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            active, name, cur = peek(read_slot(p, kit_sid)[0])
            if active:
                n += 1
                over = over or any(popcount(camp_bits(cur, m[0])) > m[3] for m in MAPS)
                print("%s: %s" % (name, status_text(cur)))
    if not n:
        raise NoSave("No character in the kit save")
    return 5 if over_limit and over else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", help="Backup folder (default: the kit folder)")
    ap.add_argument("--game", nargs="?")
    ap.add_argument("--check", action="store_true", help="Show what would change, write nothing")
    ap.add_argument("--policy", choices=("cap", "all"), default=POLICY_DEFAULT)
    ap.add_argument("--remove", action="store_true", help="Remove every temporary camp in every region")
    ap.add_argument("--status", action="store_true", help="Write nothing, only show how many camps are set per region")
    ap.add_argument("--over-limit", action="store_true", help="Like --status, exit code 5 when a region has more camps than the beta limit")
    ap.add_argument("--slot", default="all", help="Character file name, all (default, every character) or ask (ask when several)")
    ap.add_argument("--steam-root", help="Steam folder override (for testing)")
    ap.add_argument("--steam-mode", action="store_true",
                    help="When launch mode is 'Run via Steam': change the official beta save folder")
    ap.add_argument("--test-in")
    ap.add_argument("--test-out")
    ap.add_argument("--sid", type=int)
    a = ap.parse_args()
    a.status = a.status or a.over_limit
    if a.status and a.remove:
        raise Fail("--status and --remove cannot be used together")

    if a.test_in or a.test_out:
        if not (a.test_in and a.test_out and a.sid):
            raise Fail("Test mode needs --test-in, --test-out and --sid")
        return run_test(a)
    backup_root = a.backup_root or KIT_ROOT
    if not backup_root and not a.status:
        raise Fail("--backup-root is required when not run from the kit's _b\\tools")
    steam_mode = a.steam_mode or launch_pref() == "steam"
    if a.remove:
        print("Remove all temporary camps (every region)")
    elif not a.status:
        print("Set up temporary camps (Windward Plains / Oilwell Basin / Skybound Eyrie)")

    ensure_game_closed()
    root = a.steam_root or steam_root()
    if not root:
        raise Fail("Could not find the Steam install folder")
    emu = None if steam_mode else emu_target(a.game)
    appid = BETA_APPID if steam_mode else KIT_APPID
    if emu:
        kit_dir, kit_sid = emu
    else:
        acc = pick_kit_account(root, appid, ask=not a.status)
        kit_dir, kit_sid = os.path.join(root, "userdata", acc, appid, SAVE_SUB), STEAMID64_BASE + int(acc)
    if not a.status:
        print("Kit save      : %s%s" % (kit_dir, "  (Run via Steam: official beta save)" if steam_mode else ""))
    if not os.path.exists(os.path.join(kit_dir, SYSTEM_FILE)):
        raise NoSave("No kit save yet. Start the game once with [2] Start and make a character, then try again.")
    check_system(kit_dir, kit_sid)
    if a.status:
        return show_status(kit_dir, kit_sid, a.over_limit)

    chars = []
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            plain, flavor = read_slot(p, kit_sid)
            active, name = describe(plain)
            if active:
                chars.append((f, plain, flavor, name))
    if not chars:
        raise NoSave("No character in the kit save")
    if a.slot == "all":
        picked = chars
    elif a.slot != "ask":
        picked = [c for c in chars if c[0] == a.slot]
        if not picked:
            raise Fail("No character in %s" % a.slot)
    else:
        picked = [choose("Choose the kit character.",
                         [(c, "%s  [%s]" % (c[3], c[0])) for c in chars])]

    if a.policy == "cap" and not a.remove:
        print("  Camps are set only up to the beta limit (main-game rule: no more than the limit). Camps already set stay.")
    todo = []
    for f, plain, flavor, name in picked:
        out, rep, changed = apply(plain, planner_of(a))
        print("%s  [%s]" % (name, f))
        for line in rep:
            print("  - " + line)
        if changed:
            todo.append((f, out, encrypt_checked(out, kit_sid, flavor)))
        else:
            print("  Nothing changed, not saving"
                  + ("" if a.remove else " (already set)"))
    if a.check or not todo:
        return 0

    ensure_game_closed()
    bdir = backup_kit(backup_root, kit_dir)
    print("Kit save backup: %s" % bdir)
    done = []
    try:
        for f, out, enc in todo:
            with open(os.path.join(kit_dir, f), "rb") as fh:
                done.append((f, fh.read()))
            write_kit_slot(kit_dir, f, enc)
            with open(os.path.join(kit_dir, f), "rb") as fh:
                back, _ = sc.decrypt_file(fh.read(), kit_sid)
            if back != out:
                raise Fail("%s did not read back correctly after writing" % f)
            print("Written to    : %s (read back and verified)" % f)
    except BaseException as e:
        try:
            for f, raw in done:
                write_kit_slot(kit_dir, f, raw)
        except Exception as e2:
            raise Fail("Writing failed and could not be undone (%s / %s). Restore the save from the backup (%s)" % (e, e2, bdir))
        raise Fail("Writing failed, so the original save was put back: %s" % e)
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except NoSave as e:
        print("[SKIP] " + str(e))
        rc = 2
    except Fail as e:
        print("[FAIL] " + str(e))
        rc = 1
    except (EOFError, KeyboardInterrupt):
        print("[STOP] Nothing chosen, stopping (the save was not changed)")
        rc = 1
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("[FAIL] Unexpected error: %s: %s (the save was not changed)" % (type(e).__name__, e))
        rc = 1
    sys.exit(rc)
