#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apply or undo the start-up patches of MonsterHunterWilds.exe (Ascendance OBT 1.110.2.0).

After the beta ended Steam no longer gives a licence for appid 3065170 and the game stops while starting. steam_appid.txt with
2246340 (the main game, which the user owns) and a few patched checks let it start. The places and bytes are in the table below.
Another build has other bytes: then nothing is written. The original exe is kept and --restore / --uninstall bring it back.
"""
import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

import argparse
import os
import sys

PATCHES = [
    # rva, file_offset, orig, patch, desc
    (0xE6BB564, 0xE6BA964, "ff1516927c01", "31c090909090",
     "RestartAppIfNecessary -> 0"),
    (0xD89BB96, 0xD89AF96, "74", "eb",
     "GetAppID == 3065170  je -> jmp"),
    (0xD89BBD6, 0xD89AFD6, "75", "eb",
     "BIsSubscribedApp(3065170) jne -> jmp"),
    (0x5602117, 0x5601517, "0f84f8fdffff", "909090909090",
     "IsSteamRunning == false  je -> nop"),
]
EXE_NAME = "MonsterHunterWilds.exe"
APPID = "2246340"


def read_state(game):
    exe = os.path.join(game, EXE_NAME)
    if not os.path.exists(exe):
        print("File not found: %s" % exe)
        return None
    out = []
    with open(exe, "rb") as f:
        for rva, off, orig, pat, desc in PATCHES:
            f.seek(off)
            cur = f.read(len(bytes.fromhex(orig))).hex()
            if cur == orig:
                st = "orig"
            elif cur == pat:
                st = "patched"
            else:
                st = "unknown(" + cur + ")"
            out.append((rva, off, desc, st, cur))
    return out


def cmd_status(game):
    st = read_state(game)
    if st is None:
        return 1
    for rva, off, desc, s, cur in st:
        print("  RVA 0x%X  off 0x%X  %-36s  %s" % (rva, off, desc, s))
    return 0


def _apply(game, to_patched):
    exe = os.path.join(game, EXE_NAME)
    if not os.path.exists(exe):
        print("File not found: %s" % exe)
        return 1
    st = read_state(game)
    if any(x[3].startswith("unknown") for x in st):
        print("Different game version, not patching (files unchanged):")
        cmd_status(game)
        return 2
    changed = 0
    with open(exe, "r+b") as f:
        for rva, off, orig, pat, desc in PATCHES:
            expect = orig if to_patched else pat
            target = pat if to_patched else orig
            f.seek(off)
            cur = f.read(len(bytes.fromhex(orig))).hex()
            if cur == expect:
                f.seek(off)
                f.write(bytes.fromhex(target))
                changed += 1
    print(("Game patched" if to_patched else "Restored the original") + ": %d spots changed" % changed)
    return 0


def write_appid(game):
    p = os.path.join(game, "steam_appid.txt")
    with open(p, "w", encoding="ascii", newline="") as f:
        f.write(APPID)
    print("created steam_appid.txt = " + APPID)


def remove_appid(game):
    p = os.path.join(game, "steam_appid.txt")
    if not os.path.exists(p):
        return
    with open(p, "r", encoding="ascii", errors="replace") as f:
        cur = f.read().strip()
    if cur == APPID:
        os.remove(p)
        print("deleted steam_appid.txt")
    else:
        print("steam_appid.txt was not made by this tool, leaving it (value %s)" % cur)


def cmd_mode(game):
    st = read_state(game)
    if st is None:
        print("missing")
        return 1
    states = [x[3] for x in st]
    ap = os.path.join(game, "steam_appid.txt")
    has_appid = False
    if os.path.exists(ap):
        with open(ap, "r", encoding="ascii", errors="replace") as f:
            has_appid = (f.read().strip() == APPID)
    if any(s.startswith("unknown") for s in states):
        print("unknown")
    elif all(s == "patched" for s in states) and has_appid:
        print("patched")
    elif all(s == "orig" for s in states) and not has_appid:
        print("original")
    else:
        print("partial")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--mode", action="store_true",
                    help="prints one word: patched / original / partial / unknown / missing")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--install", action="store_true",
                    help="apply + create steam_appid.txt=2246340")
    ap.add_argument("--uninstall", action="store_true",
                    help="restore + delete steam_appid.txt (state for running via Steam)")
    a = ap.parse_args()

    if a.status:
        return cmd_status(a.game)
    if a.mode:
        return cmd_mode(a.game)
    if a.uninstall:
        rc = _apply(a.game, False)
        if rc == 0:
            remove_appid(a.game)
        return rc
    if a.restore:
        return _apply(a.game, False)
    if a.install:
        rc = _apply(a.game, True)
        if rc == 0:
            write_appid(a.game)
        return rc
    if a.apply:
        return _apply(a.game, True)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
