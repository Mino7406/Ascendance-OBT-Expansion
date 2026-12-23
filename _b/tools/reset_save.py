#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reset the kit's save (asked inside menu [7]).

Deletes only the character and settings files the kit uses (SS4_*), after a backup in <kit>/_backup_save/<time>.
Never deletes saves of the main game (data00-1.bin, data001Slot.bin, SS1_*) or of the official beta (folder 3065170).
--list only shows the files, --delete makes the backup and deletes them.
"""
import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from beta_save import Fail, KIT_APPID, SAVE_SUB, steam_root, backup_kit, ensure_game_closed  # noqa: E402


def targets(root):
    dirs = []
    if root:
        dirs += glob.glob(os.path.join(root, "userdata", "*", KIT_APPID, SAVE_SUB))
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        dirs.append(os.path.join(appdata, "GSE Saves", KIT_APPID, SAVE_SUB))
    out = []
    for d in dirs:
        files = sorted(p for p in glob.glob(os.path.join(d, "SS4_*"))
                       if os.path.isfile(p) and os.path.basename(p).startswith("SS4_"))
        if files:
            out.append((d, files))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True)
    ap.add_argument("--steam-root")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--delete", action="store_true")
    a = ap.parse_args()

    found = targets(a.steam_root or steam_root())
    if not found:
        print("No kit save to delete")
        return 3
    for d, files in found:
        print("Kit save folder: %s" % d)
        print("  %d files: %s" % (len(files), ", ".join(os.path.basename(f) for f in files)))
    if a.list:
        return 0

    ensure_game_closed()
    for d, files in found:
        bdir = backup_kit(a.backup_root, d)
        for f in files:
            b = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(b) or os.path.getsize(b) != os.path.getsize(f):
                raise Fail("Could not verify the backup, not deleted: %s" % f)
        for f in files:
            os.remove(f)
        print("Backup: %s" % bdir)
        print("Deleted: %d (%s)" % (len(files), d))
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Fail as e:
        print("[FAIL] " + str(e))
        rc = 1
    except Exception as e:
        print("[FAIL] Unexpected error: %s: %s (the save was not deleted)" % (type(e).__name__, e))
        rc = 1
    raise SystemExit(rc)
