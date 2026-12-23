#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Merge gear, items and money of a main-game character into the kit's (beta) character. Menu [5].

The main game's save is only read. The one file this script writes is the kit's character file (SS4_data002 to 004Slot.bin);
the write function stops at any other name.
Merged (what the kit's character already has stays): items and decorations (the larger count), item discovery, mission
clear flags, weapons, armor, charms and kinsects, artian parts, layered gear, money and points (the larger value).
Not touched: worn gear, progress, looks, Palico gear, name and hunter ID.
"""
import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

import argparse
import copy
import glob
import os
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_crypto as sc   # noqa: E402
import rsz_save as rz      # noqa: E402
from beta_save import (Fail, ensure_game_closed, STEAMID64_BASE, SAVE_SUB, SLOT_FILES, SYSTEM_FILE,  # noqa: E402
                       KIT_APPID, BETA_APPID, steam_root, most_recent_account, emu_target, backup_kit,
                       check_system, fix_glaive_links)
from layered_looks import move_old_female_looks, merge_outer_armor, unlock_ex_ciel, unlock_kinsect_looks  # noqa: E402

MAIN_APPID = "2246340"
MAIN_FILE = "data001Slot.bin"

EMPTY_EQUIP = 0x8D
KINSECT = 0x25
WEAPON = 0x0D
INSECT_GLAIVE = 10
ALIGN_BASE = 20000
NO_ID16 = 0xFFFF
NO_ID32 = 0xFFFFFFFF
CAT_NAME = {0x00: "Armor (male)", 0x01: "Armor (female)", 0x0D: "Weapon", 0x15: "Talisman", 0x25: "Kinsect"}


def equip_cat(cg):
    return cg
EQUIP_KEY = ["Category_Gender", "FreeVal0", "FreeVal1", "FreeVal2",
             "BonusByCreating", "BonusByGrinding", "GrindingNum"]


def write_kit_slot(kit_dir, fname, data):
    if fname not in SLOT_FILES or not fname.startswith("SS4_"):
        raise Fail("Safety check: will not write to %s, which is not a kit character file" % fname)
    dst = os.path.join(kit_dir, fname)
    tmp = dst + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dst)


def read_save(path, sid):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        plain, flavor = sc.decrypt_file(raw, sid)
    except sc.InvalidSave as e:
        raise Fail("Could not decrypt %s: %s" % (os.path.basename(path), e))
    return plain, flavor


def hunters(plain):
    try:
        tops, tail = rz.parse_file(plain)
    except Exception:
        raise Fail("Could not read the save contents (file damaged or different game version)")
    top = tops[0][1]
    if top.hash == rz.name_hash("app.savedata.cUserSaveParam"):
        return tops, tail, [(0, top)]
    if not top.has("_Data"):
        raise Fail("Unexpected save layout")
    arr = top.arr("_Data")
    return tops, tail, [(i, v[1]) for i, v in enumerate(arr["vals"])]


def is_active(h):
    return h.int("Active") == 1


def label(h):
    return "%s (%s)" % (h.cls("_BasicData").str("CharName"), h.str("HunterShortId"))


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


def ival(e, name):
    return e[1].int(name)


def mandrake_get(c, name):
    raw = c.field(name)[2][2]
    a, k = struct.unpack_from("<QQ", raw, 0)
    if k == 0 or a % k:
        raise Fail("Could not parse the %s value" % name)
    return a // k, k


def mandrake_set(c, name, value, key):
    f = c.field(name)
    f[2] = ("sized", 16, struct.pack("<QQ", value * key, key))


def merge_money(src, dst, rep):
    sb, db = src.cls("_BasicData"), dst.cls("_BasicData")
    for name, ko in (("Money", "Money"), ("Point", "Points"), ("TotalMoney", None), ("TotalPoint", None)):
        sv, _ = mandrake_get(sb, name)
        dv, key = mandrake_get(db, name)
        if sv > dv:
            mandrake_set(db, name, sv, key)
            if ko:
                rep.append("%s %s -> %s" % (ko, format(dv, ","), format(sv, ",")))


BETA_ITEM_RANGES = (
    (1, 21), (23, 62), (66, 67), (69, 77), (80, 106), (113, 131), (139, 148), (151, 184), (186, 186),
    (188, 192), (195, 278), (280, 403), (405, 411), (413, 452), (454, 460), (462, 494), (496, 499),
    (502, 596), (598, 616), (618, 690), (698, 708), (710, 715), (717, 717), (719, 724), (726, 741),
    (743, 745), (747, 756), (758, 772), (774, 776), (778, 792), (794, 811), (813, 830), (832, 834),
    (836, 838), (1503, 1513), (1519, 1519), (1524, 1524), (1529, 1529), (1535, 1536), (1538, 1538),
    (1575, 1575), (1596, 1599), (1601, 1604), (1676, 1676), (1686, 1690), (1911, 1911), (1941, 1943),
    (1946, 1946), (1949, 1949), (1952, 1952), (1956, 1957), (1960, 1961), (1964, 1964), (1991, 1991),
    (2006, 2009), (2011, 2013), (2072, 2073), (2076, 2076), (2094, 2094), (2114, 2114), (2147, 2147))


def beta_box_item(i):
    return any(a <= i <= b for a, b in BETA_ITEM_RANGES)


def merge_counted(src_arr, dst_arr, id_name, empty, limit, extra=None, src_more=(), allow=None, rejected=None):
    want = {}
    for arr in (src_arr,) + tuple(src_more):
        for e in arr["vals"]:
            i, n = ival(e, id_name), ival(e, "Num")
            if i != empty and n > 0 and (limit is None or i < limit):
                if allow is not None and not allow(i):
                    if rejected is not None:
                        rejected.add(i)
                    continue
                want[i] = want.get(i, 0) + n
    have = {}
    for idx, e in enumerate(dst_arr["vals"]):
        i = ival(e, id_name)
        if i != empty and ival(e, "Num") > 0:
            have[i] = idx
    for i, n in (extra or {}).items():
        base = max(want.get(i, 0), ival(dst_arr["vals"][have[i]], "Num") if i in have else 0)
        want[i] = base + n
    raised = added = skipped = 0
    free = [idx for idx, e in enumerate(dst_arr["vals"])
            if ival(e, id_name) == empty or ival(e, "Num") == 0]
    for i, n in sorted(want.items()):
        n = min(n, 9999)
        if i in have:
            e = dst_arr["vals"][have[i]][1]
            if n > e.int("Num"):
                e.set_int("Num", n)
                raised += 1
        elif free:
            e = dst_arr["vals"][free.pop(0)][1]
            e.set_int(id_name, i)
            e.set_int("Num", n)
            added += 1
        else:
            skipped += 1
    return added, raised, skipped


def equip_key(c):
    return tuple(c.int(n) for n in EQUIP_KEY) + tuple(rz.arr_ints(c.arr("BowgunCustomizeId"))[:4])


def merge_equip(src_eq, dst_eq, rep):
    sbox, dbox = src_eq.arr("_EquipBox"), dst_eq.arr("_EquipBox")
    known = set(CAT_NAME) | {equip_cat(e[1].int("Category_Gender")) for e in dbox["vals"]}
    known.discard(EMPTY_EQUIP)
    pool = {}
    for idx, e in enumerate(dbox["vals"]):
        c = e[1]
        if c.int("Category_Gender") != EMPTY_EQUIP:
            pool.setdefault(equip_key(c), []).append(idx)
    free = [idx for idx, e in enumerate(dbox["vals"]) if e[1].int("Category_Gender") == EMPTY_EQUIP]
    if not free:
        raise Fail("No free space in the kit equipment box")
    template = copy.deepcopy(dbox["vals"][free[0]][1])
    used_entry = {e[1].int("EntryNum") for e in dbox["vals"] if e[1].int("Category_Gender") != EMPTY_EQUIP}
    next_entry = [max(used_entry or {0}) + 1]

    def take_entry():
        while next_entry[0] in used_entry:
            next_entry[0] += 1
        used_entry.add(next_entry[0])
        return next_entry[0]

    moved = {}
    new_items = []
    gems = {}
    counts = {}
    skipped = [0]
    unknown = {}

    def src_kinsect(s):
        if s.int("Category_Gender") != WEAPON or s.int("FreeVal0") != INSECT_GLAIVE:
            return None
        ref = s.int("FreeVal3")
        if ref < len(sbox["vals"]) and sbox["vals"][ref][1].int("Category_Gender") == KINSECT:
            return ref
        return None

    def add_new(sidx, s, didx, entry):
        c = copy.deepcopy(template)
        for n in EQUIP_KEY + ["FreeVal3", "FreeVal4", "FreeVal5"]:
            c.set_int(n, s.int(n))
        bow = rz.arr_ints(s.arr("BowgunCustomizeId"))
        dl = len(c.arr("BowgunCustomizeId")["vals"])
        rz.set_arr_ints(c.arr("BowgunCustomizeId"), (bow + [NO_ID16] * dl)[:dl])
        al = len(c.arr("EquipmentAccessoryIdArray")["vals"])
        rz.set_arr_ints(c.arr("EquipmentAccessoryIdArray"), [NO_ID16] * al)
        for g in rz.arr_ints(s.arr("EquipmentAccessoryIdArray")):
            if g != NO_ID16:
                gems[g] = gems.get(g, 0) + 1
        c.set_int("EntryNum", entry)
        dbox["vals"][didx] = ("cls", c)
        moved[sidx] = didx
        new_items.append((sidx, didx))
        name = CAT_NAME.get(equip_cat(s.int("Category_Gender")), "Other")
        counts[name] = counts.get(name, 0) + 1

    def match_or_add(sidx, s):
        k = equip_key(s)
        if pool.get(k):
            moved[sidx] = pool[k].pop(0)
            return
        cg = s.int("Category_Gender")
        if equip_cat(cg) not in known:
            unknown[cg] = unknown.get(cg, 0) + 1
            return
        if not free:
            skipped[0] += 1
            return
        add_new(sidx, s, free.pop(0), take_entry())

    for sidx, e in enumerate(sbox["vals"]):
        cg = e[1].int("Category_Gender")
        if cg not in (EMPTY_EQUIP, KINSECT):
            match_or_add(sidx, e[1])

    need_copy = {src_kinsect(sbox["vals"][si][1]) for si, _ in new_items} - {None}
    for sidx, e in enumerate(sbox["vals"]):
        s = e[1]
        if s.int("Category_Gender") != KINSECT:
            continue
        if sidx not in need_copy:
            match_or_add(sidx, s)
            continue
        slot = next((d for d in free if ALIGN_BASE + d not in used_entry), None)
        if slot is None:
            skipped[0] += 1
            continue
        free.remove(slot)
        used_entry.add(ALIGN_BASE + slot)
        add_new(sidx, s, slot, ALIGN_BASE + slot)

    for sidx, didx in new_items:
        ref = src_kinsect(sbox["vals"][sidx][1])
        if ref is not None:
            dbox["vals"][didx][1].set_int("FreeVal3", moved.get(ref, NO_ID32))

    if counts:
        rep.append("Gear added: " + ", ".join("%s %d" % kv for kv in sorted(counts.items())))
    else:
        rep.append("Gear added: none (the kit already has everything)")
    total, have = {}, {}
    for sidx, e in enumerate(sbox["vals"]):
        cg = e[1].int("Category_Gender")
        if cg == EMPTY_EQUIP:
            continue
        total[cg] = total.get(cg, 0) + 1
        if sidx in moved:
            have[cg] = have.get(cg, 0) + 1
    rep.append("Main-game gear now in the kit: " + ", ".join(
        "%s %d/%d" % (CAT_NAME.get(cg, "0x%02X" % cg), have.get(cg, 0), n) for cg, n in sorted(total.items())))
    if skipped[0]:
        rep.append("Skipped %d pieces of gear (no free space in the kit equipment box)" % skipped[0])
    if unknown:
        rep.append("Skipped %d pieces of gear (a type the beta does not have: %s)"
                   % (sum(unknown.values()), ", ".join("0x%02X" % c for c in sorted(unknown))))
    return gems


def merge_artian(src_eq, dst_eq):
    sarr, darr = src_eq.arr("_ArtianPartsBox"), dst_eq.arr("_ArtianPartsBox")
    keyf = ("Type_FixedId", "Performance_FixedId", "Rare_FixedId", "Bonus_FixedId")
    want = {}
    for e in sarr["vals"]:
        c = e[1]
        if c.int("Num") > 0:
            k = tuple(c.int(n) for n in keyf)
            if k not in want or c.int("Num") > want[k].int("Num"):
                want[k] = c
    have = {}
    free = []
    for idx, e in enumerate(darr["vals"]):
        c = e[1]
        if c.int("Num") > 0:
            have[tuple(c.int(n) for n in keyf)] = c
        else:
            free.append(idx)
    added = 0
    for k, s in want.items():
        if k in have:
            if s.int("Num") > have[k].int("Num"):
                have[k].set_int("Num", s.int("Num"))
                added += 1
        elif free:
            darr["vals"][free.pop(0)] = ("cls", copy.deepcopy(s))
            added += 1
    return added


def or_bits(src_flag, dst_flag):
    s = rz.arr_ints(src_flag.arr("_Value"))
    da = dst_flag.arr("_Value")
    d = rz.arr_ints(da)
    limit = dst_flag.int("_MaxElement")
    new = 0
    for i, w in enumerate(s[:len(d)]):
        for b in range(32):
            if (w >> b) & 1 and not (d[i] >> b) & 1 and i * 32 + b < limit:
                d[i] |= 1 << b
                new += 1
    rz.set_arr_ints(da, d)
    return new


POUCH_ITEM = "_PouchItem"


def pouch_arrays(item_cls):
    if not item_cls.has(POUCH_ITEM):
        return []
    a = item_cls.arr(POUCH_ITEM)
    if all(e[0] == "cls" and e[1].has("ItemIdFixed") and e[1].has("Num") for e in a["vals"]):
        return [a]
    return []


ARMOR_RECORD_FLAGS = (0xEAE35623, 0xFA3B14A8)


def is_flag(c):
    return c.has("_Value") and c.has("_MaxElement")


def or_flag_tree(src_cls, dst_cls):
    if is_flag(src_cls) and is_flag(dst_cls):
        return or_bits(src_cls, dst_cls)
    n = 0
    dst_by = {f[0]: f[2] for f in dst_cls.fields}
    for fh, _t, v in src_cls.fields:
        dv = dst_by.get(fh)
        if v[0] == "cls" and dv is not None and dv[0] == "cls":
            n += or_flag_tree(v[1], dv[1])
    return n


def merge_armor_records(se, de):
    sby = {f[0]: f[2] for f in se.fields}
    dby = {f[0]: f[2] for f in de.fields}
    n = 0
    for h in ARMOR_RECORD_FLAGS:
        sv, dv = sby.get(h), dby.get(h)
        if sv is not None and dv is not None and sv[0] == "cls" and dv[0] == "cls":
            n += or_flag_tree(sv[1], dv[1])
    return n


ITEM_FLAGS = (("_Item", "_ItemFoundFlag"), ("_Item", "_ItemCheckedFlag"),
              ("_ItemRecipe", "_CraftedFlag"), ("_ItemRecipe", "_SetupFlag"))


def merge_item_flags(src, dst):
    n = 0
    for owner, name in ITEM_FLAGS:
        if src.has(owner) and dst.has(owner) and src.cls(owner).has(name) and dst.cls(owner).has(name):
            n += or_bits(src.cls(owner).cls(name), dst.cls(owner).cls(name))
    return n


MISSION_FLAGS = ("_MissionClearFlag", "_ObjectiveClearFlag", "_QuestClearFlag", "_QuestCheckFlag")


def merge_mission_flags(src, dst):
    if not (src.has("_Mission") and dst.has("_Mission")):
        return 0
    sm, dm = src.cls("_Mission"), dst.cls("_Mission")
    n = 0
    for name in MISSION_FLAGS:
        if sm.has(name) and dm.has(name):
            n += or_bits(sm.cls(name), dm.cls(name))
    return n


def merge_hunter(src, dst):
    rep = []
    si, di = src.cls("_Item"), dst.cls("_Item")
    limit = dst.cls("_Item").cls("_ItemFoundFlag").int("_MaxElement")
    pouch = pouch_arrays(si)
    rejected = set()
    a, r, s = merge_counted(si.arr("_BoxItem"), di.arr("_BoxItem"), "ItemIdFixed", 0, limit, src_more=pouch,
                            allow=beta_box_item, rejected=rejected)
    rep.append("Item box: %d new items, %d increased%s" % (a, r, (", %d could not be added (no free space)" % s) if s else ""))
    if rejected:
        rep.append("Skipped %d items the beta does not have (IDs: %s)"
                   % (len(rejected), ", ".join(str(i) for i in sorted(rejected))))
    rep.append("Item discovery / crafting recipe unlocks: %d newly enabled"
               % merge_item_flags(src, dst))
    rep.append("Mission clear records (unlock armor upgrade caps): %d newly enabled" % merge_mission_flags(src, dst))

    se, de = src.cls("_Equip"), dst.cls("_Equip")
    gems = merge_equip(se, de, rep)
    acc_limit = len(de.arr("AccessoryFavoriteFlag")["vals"])
    a, r, s = merge_counted(se.arr("_AccessoryBox"), de.arr("_AccessoryBox"), "ID", NO_ID32, acc_limit, gems)
    rep.append("Decoration box: %d new decorations, %d increased%s" % (a, r, (", %d not added (no space)" % s) if s else ""))

    rep.append("Artian parts: %d added or increased" % merge_artian(se, de))

    move_old_female_looks(de, rep)
    merge_outer_armor(se, de, rep)
    n = 0
    sw, dw = se.cls("_OuterWeaponFlagParam"), de.cls("_OuterWeaponFlagParam")
    for fh, t, v in sw.fields:
        if v[0] == "cls":
            for f2 in dw.fields:
                if f2[0] == fh and f2[2][0] == "cls":
                    n += or_bits(v[1], f2[2][1])
    rep.append("Layered equipment (weapon looks) unlocks: %d newly enabled" % n)
    rep.append("Armor records (male/female): %d newly enabled" % merge_armor_records(se, de))
    unlock_ex_ciel(de, rep)
    unlock_kinsect_looks(de, rep)

    merge_money(src, dst, rep)

    nfix = fix_glaive_links(de)
    if nfix:
        rep.append("Fixed insect glaive kinsect links: %d (they crashed the game when equipped)" % nfix)
    return rep


def pick_main_account(root):
    cands = [d.split(os.sep)[-4] for d in glob.glob(os.path.join(root, "userdata", "*", MAIN_APPID, SAVE_SUB))
             if os.path.exists(os.path.join(d, MAIN_FILE))]
    cands = [c for c in cands if c.isdigit()]
    if not cands:
        raise Fail("Could not find the main-game save (%s). Make sure the main game has saved at least once on this PC" % MAIN_FILE)
    if len(cands) == 1:
        return cands[0]
    recent = most_recent_account(root)
    return recent if recent in cands else choose("There are several Steam accounts with a main-game save.", [(c, c) for c in cands])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True)
    ap.add_argument("--game")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--steam-root", help="Steam folder override (for testing)")
    ap.add_argument("--steam-mode", action="store_true",
                    help="When launch mode is 'Run via Steam': merge into the official beta save folder the game uses")
    a = ap.parse_args()

    root = a.steam_root or steam_root()
    if not root:
        raise Fail("Could not find the Steam install folder")
    acc = pick_main_account(root)
    sid = STEAMID64_BASE + int(acc)
    main_dir = os.path.join(root, "userdata", acc, MAIN_APPID, SAVE_SUB)
    emu = None if a.steam_mode else emu_target(a.game)
    appid = BETA_APPID if a.steam_mode else KIT_APPID
    kit_dir, kit_sid = emu if emu else (os.path.join(root, "userdata", acc, appid, SAVE_SUB), sid)
    print("Main save     : %s  (read only)" % os.path.join(main_dir, MAIN_FILE))
    print("Kit save      : %s%s" % (kit_dir, "  (Steam emu)" if emu else "  (Run via Steam: official beta save)" if a.steam_mode else ""))
    if not os.path.exists(os.path.join(kit_dir, SYSTEM_FILE)):
        raise Fail("No kit save yet. Start the game once with [2] Start and make a character (or import one with [4]), then try again.")
    check_system(kit_dir, kit_sid)

    kit_chars = []
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            plain, flavor = read_save(p, kit_sid)
            tops, tail, hs = hunters(plain)
            if is_active(hs[0][1]):
                kit_chars.append(((f, plain, flavor, tops, tail, hs[0][1]), "%s  [%s]" % (label(hs[0][1]), f)))
    if not kit_chars:
        raise Fail("No character in the kit save. Make a character in the game or import the beta character with [4], then try again.")
    f, plain, flavor, tops, tail, dst = choose("Choose the kit character to merge into.", kit_chars)

    mplain, _ = read_save(os.path.join(main_dir, MAIN_FILE), sid)
    _, _, mh = hunters(mplain)
    act = [(h, "Slot %d: %s" % (i + 1, label(h))) for i, h in mh if is_active(h)]
    if not act:
        raise Fail("No character in the main-game save")
    src = choose("Choose the main-game character to import from.", act)
    print("Main character: %s" % label(src))
    print("Kit character : %s  [%s]" % (label(dst), f))

    rep = merge_hunter(src, dst)
    out_plain = rz.write_file(tops, tail)
    for line in rep:
        print("  - " + line)
    if a.check:
        return 0
    if out_plain == plain:
        print("Nothing changed, not saving (everything is already merged)")
        return 0

    rz.parse_file(out_plain)
    enc = sc.encrypt_file(out_plain, kit_sid, flavor)
    if sc.decrypt_file(enc, kit_sid)[0] != out_plain:
        raise Fail("Re-encryption did not verify, stopping (kit save unchanged)")

    ensure_game_closed()
    bdir = backup_kit(a.backup_root, kit_dir)
    print("Kit save backup: %s" % bdir)
    write_kit_slot(kit_dir, f, enc)
    print("Written to    : %s" % f)
    return 0


if __name__ == "__main__":
    try:
        rc = main()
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
    raise SystemExit(rc)
