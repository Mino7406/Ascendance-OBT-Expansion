#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unlock layered gear for the kit's character (used by beta_save.py and main_save.py). Changes app.savedata.cEquipParam only.

Armor, _OuterArmorFlags: bit = gender (male 0, female 1) x K + series (app.ArmorDef.SERIES) x 5 + part (head 0, chest 1, arms 2, waist 3, legs 4).
  K is the number of series x 5: 1205 in the main game, 2485 in the beta. The beta does not move the bits, so for a character
  that came from the main game the female bits lie in the place of male series 241 to 481 and female looks are locked.
Kinsects, _OuterInsectFlags_MR: bit = app.WeaponDef.RodInsectID. Only the beta has it.
When _MaxElement in the save differs from the values below, the game has changed and nothing is written.
"""
import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

import rsz_save as rz  # noqa: E402

MAIN_K, MAIN_MAX = 1205, 2400
BETA_K, BETA_MAX = 2485, 5000
INSECT_MAX = 100
KINSECT_CAT = 0x25

LOOK_RANGES = (
    (155, 159), (180, 189), (195, 199), (205, 209), (215, 215), (220, 220), (227, 227), (232, 232), (239, 239),
    (244, 254), (256, 256), (261, 261), (265, 265), (270, 270), (275, 309), (315, 319), (325, 429), (438, 438),
    (443, 443), (445, 549), (555, 559), (565, 616), (618, 621), (624, 624), (628, 628), (630, 631), (635, 669),
    (674, 679), (685, 685), (690, 694), (700, 700), (775, 780), (785, 790), (795, 795), (805, 805), (810, 870),
    (875, 882), (884, 890), (895, 899), (903, 903), (905, 920), (930, 930), (935, 940), (945, 950), (955, 960),
    (965, 965), (970, 995), (1000, 1000), (1005, 1005), (1010, 1010), (1015, 1025), (1030, 1030), (1035, 1040),
    (1045, 1045), (1050, 1050), (1055, 1055), (1060, 1060), (1065, 1065), (1071, 1071), (1076, 1076),
    (1080, 1080), (1095, 1096), (1102, 1102), (1123, 1123), (1125, 1125), (1130, 1139),
)
LOOKS = frozenset(x for a, b in LOOK_RANGES for x in range(a, b + 1))
OLD_FEMALE = frozenset(MAIN_K + x for x in LOOKS)
EX_CIEL = 383
EX_MALE = frozenset(range(383 * 5, 388 * 5))

KINSECT_PREV = {0: None, 1: 0, 2: 0, 3: 0, 4: 1, 5: 1, 6: 2, 7: 2, 8: 3, 9: 3, 10: None,
                11: 10, 12: 10, 13: 10, 14: 11, 15: 11, 16: 12, 17: 12, 18: 13, 19: 13, 20: None}


def flag_bits(flag):
    return {i * 32 + b for i, w in enumerate(rz.arr_ints(flag.arr("_Value"))) for b in range(32) if (w >> b) & 1}


def put_flag_bits(flag, bits):
    arr = flag.arr("_Value")
    words = [0] * len(arr["vals"])
    for b in bits:
        words[b // 32] |= 1 << (b % 32)
    rz.set_arr_ints(arr, words)


def look_flag(equip, name, maximum):
    if not equip.has(name):
        return None
    flag = equip.cls(name)
    if flag.int("_MaxElement") != maximum or len(flag.arr("_Value")["vals"]) * 32 < maximum:
        return None
    return flag


def skipped(what):
    return "%s: skipped, unexpected save layout" % what


def move_old_female_looks(equip, rep):
    flag = look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    if flag is None:
        rep.append(skipped("Female looks"))
        return
    bits = flag_bits(flag)
    move = bits & OLD_FEMALE
    left = {b for b in bits if MAIN_K <= b < 2 * MAIN_K} - move - EX_MALE
    if move:
        put_flag_bits(flag, (bits - move) | {b - MAIN_K + BETA_K for b in move})
        rep.append("Fixed %d locked female looks" % len(move))
    if left:
        rep.append("Left %d unknown look values as they were" % len(left))


def merge_outer_armor(main_equip, equip, rep):
    src, dst = look_flag(main_equip, "_OuterArmorFlags", MAIN_MAX), look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    if src is None or dst is None:
        rep.append(skipped("Layered armor"))
        return
    old = flag_bits(dst)
    want = {b // MAIN_K * BETA_K + b % MAIN_K for b in flag_bits(src) if b < 2 * MAIN_K}
    put_flag_bits(dst, old | want)
    rep.append("Layered armor: %d male, %d female newly unlocked"
               % (sum(b < BETA_K for b in want - old), sum(b >= BETA_K for b in want - old)))


def unlock_ex_ciel(equip, rep):
    flag = look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    if flag is None:
        rep.append(skipped("EX Ciel looks"))
        return
    old = flag_bits(flag)
    want = {sex * BETA_K + EX_CIEL * 5 + part for sex in (0, 1) for part in range(5)}
    put_flag_bits(flag, old | want)
    rep.append("EX Ciel looks (male/female): %d newly unlocked" % len(want - old))


def unlock_kinsect_looks(equip, rep):
    flag = look_flag(equip, "_OuterInsectFlags_MR", INSECT_MAX)
    if flag is None:
        rep.append(skipped("Kinsect looks"))
        return
    old, want = flag_bits(flag), set()
    for e in equip.arr("_EquipBox")["vals"]:
        if e[1].int("Category_Gender") == KINSECT_CAT:
            i = e[1].int("FreeVal0")
            while i in KINSECT_PREV and i not in want:
                want.add(i)
                i = KINSECT_PREV[i]
    put_flag_bits(flag, old | want)
    rep.append("Kinsect looks: %d newly unlocked" % len(want - old))
