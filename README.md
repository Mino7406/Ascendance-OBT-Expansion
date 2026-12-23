# Ascendance OBT Expansion – Easy Installer

An **unofficial, fan-made** kit for playing the closed *Monster Hunter Wilds: Ascendance* beta **offline**. It can also add ten main-game monsters to the beta; for that, **Monster Hunter Wilds itself must be installed** on the same PC.

It is not DLC and not a Capcom product. The beta servers are closed, so the beta no longer gets past its connection check. This kit runs a **small server on your own PC** that answers the game instead, and you keep playing the beta client alone.

![How it works: the game talks to a local server on your PC instead of the closed Capcom beta server](docs/images/00_how-it-works.png)

- ✅ **Works**: solo play (character creation, lobby, quests, saving), continuing your **official beta save**, bringing in **main-game gear, items and layered looks**, hunting **10 main-game monsters** (main game required)
- ❌ **Does not work**: multiplayer

> [!WARNING]
> For **single-player use only**. This project is not affiliated with or endorsed by Capcom, Valve or Nexus Mods.
> While it is in use it changes a few things on your PC: a local certificate, the hosts file and the beta's exe. [Everything it changes is listed here](#what-the-kit-changes-on-your-pc), and menu **`7`** undoes it. Use it at your own risk.

**New here? Follow steps 1 to 5 in order.** Most problems come from skipping a step.

1. [What you need](#1-what-you-need)
2. [Download and extract](#2-download-and-extract)
3. [Install (Start.cmd → 1)](#3-install-startcmd--1)
4. [Play (Start.cmd → 2)](#4-play-startcmd--2)
5. [The first launch](#5-the-first-launch)
6. [Import a save (4 and 5)](#6-import-a-save-4-and-5)
7. [Main-game monsters (+)](#7-main-game-monsters-)
8. [Steam says "Game not released", or the game closes at once](#8-steam-says-game-not-released-or-the-game-closes-at-once)

[Temporary camps (C)](#temporary-camps-c) · [Updating](#updating-to-a-new-version) · [Menu overview](#menu-overview) · [Troubleshooting](#troubleshooting) · [Uninstall](#uninstall-please-do-this-when-you-are-finished) · [What the kit changes](#what-the-kit-changes-on-your-pc)

---

## 1. What you need

- Windows 10 or 11, 64-bit
- **Monster Hunter Wilds: Ascendance Beta test**, installed through Steam. The kit does not contain the game. If you never installed the beta, Steam may no longer offer it, and the kit cannot help with that.
- **Steam running and signed in.** You start the game from the kit, but Steam has to be open.
- A Steam account that owns **Monster Hunter Wilds** is strongly recommended. In its default mode the kit makes the beta identify itself to Steam as the main game, so without it the beta will probably close right after starting.
- Only for [main-game monsters](#7-main-game-monsters-): the main game **installed** on the same PC.
- Only for [importing main-game gear](#6-import-a-save-4-and-5): a main-game save on the same PC.

You do **not** need to install Python or type any commands. Python and the packages it needs are already in the ZIP, inside `_runtime`. They are used only by this kit and are not installed into Windows.

**The kit never goes online by itself.** It has no updater, no downloader and no telemetry.

---

## 2. Download and extract

![Download the ZIP from the Releases page and extract the whole folder](docs/images/02_download.png)

1. Download `Ascendance-OBT-Expansion-v....zip` from the [**Releases**](https://github.com/Mino7406/Ascendance-OBT-Expansion/releases/latest) page, under **Assets**. Do not use **Source code (zip)** or **Code → Download ZIP**: those are only the source code, without the Python the kit needs.
2. Right-click the ZIP and choose **Extract All**. Do not run anything from inside the ZIP.
3. Keep the `Ascendance-OBT-Expansion` folder somewhere simple, such as the Desktop. It does not belong in the game folder, and a mod manager cannot install it.

```
Ascendance-OBT-Expansion\
   _b
   _downloads     <- for menu [+] only, see step 7
   _kit
   _runtime       <- the kit's own Python
   docs
   LICENSE
   NAME.txt
   README.md
   THIRD_PARTY_NOTICES.md
   Start.cmd      <- the only file you need
   VERSION
   Diagnose.cmd   <- run this if something does not work
```

> Avoid folder paths that contain brackets or the characters `!` `&` `%` `^`.

---

## 3. Install (Start.cmd → 1)

![Install: choose 1 in the menu and click Yes on the certificate window](docs/images/03_install.png)

1. Double-click `Start.cmd`.
2. Type **`1`** and press Enter.
3. Windows asks **"Do you want to install this certificate?"** Click **Yes**. The certificate is created on your PC, for your PC only.
4. When it is done you return to the menu. Leave the window open.

The last step, **`[5/5]`**, should show these lines. If the game is already patched, `0 spots changed` is normal.

```
Game patched: 4 spots changed
created steam_appid.txt = 2246340
```

The kit normally finds the game on any drive. If it asks for the game folder, drag the folder into the window and press Enter (Steam → right-click the beta → Manage → Browse local files). It remembers the folder.

---

## 4. Play (Start.cmd → 2)

![Play: choose 2, click Yes on the administrator prompt and Cancel on the firewall window](docs/images/04_run.png)

Type **`2`** and press Enter. The local server starts, then the game.

- **"Do you want to allow this app to make changes to your device?"** → **Yes**. This appears every time. It lets the kit point Capcom's beta server addresses to your own PC while you play. If you click No, the game is not started. When you close the game, this is undone automatically.
- **A Windows firewall window** → **Cancel**. The server is only for your own PC, so nothing outside needs to reach it.

**From now on, `Start.cmd` → `2` is all you need.** When you are done, use **`3`** to stop the server.
Always quit **from the in-game menu**, otherwise your latest progress may not be saved.

> Do not start the beta with Steam's **Play** button or by opening `MonsterHunterWilds.exe`. The server addresses are not redirected then, and the game cannot connect.

> **Want to play the main game?** Just start it. If the local server is still running, the kit notices the main game and stops itself, so the main game connects normally. The menu shows a short note about it the next time you open the kit.

---

## 5. The first launch

![First launch: choose your country, and on the terms screen click the middle button](docs/images/05_first-screen.png)

Set the in-game language to **English**. The local server answers the start screens in English.

| Screen | What to do |
|---|---|
| Country/Region | Choose your country and confirm. If it is not in the list, any other one works too |
| Terms (three buttons) | Click the **middle** button. The **left** one closes the game, and the right one only opens the agreement |

After that, create a character (or [import one](#6-import-a-save-4-and-5)), enter the lobby and play.

---

## 6. Import a save (4 and 5)

![Import a save: 4 brings over your beta character, 5 merges main-game gear into the kit character](docs/images/06_save.png)

**Before the first import:** start the game once with `2`, reach at least the **title screen**, and quit. This creates the save folder. Menu `5` also needs a character to merge into, so create one first or import one with `4`.

Then, **with the game closed**, choose `4` or `5` and answer `y`. The kit always copies the current kit save to `_backup_save\<date_time>` before it changes anything.

| Menu | What it does |
|---|---|
| **4** Beta save | Brings over your character from the official beta: looks, gear, items and progress. It **replaces** the kit character in the same slot, including anything you merged into it with `5` |
| **5** Main save | **Merges** weapons, armor, talismans, kinsects, decorations, items, Artian parts, money and points from your main-game character into the kit character, adds its unlock records (see below) and unlocks layered gear |

Want both? Do **`4` first, then `5`**. If you use `4` again later, run `5` again too.

**How `5` merges**

- **Your main-game save is only read, never changed.**
- What the kit character already has stays. Only missing gear is added. For items, decorations and money, the higher amount wins.
- Running it again does not duplicate anything. Items and money you spent are topped up again.
- Cleared missions and quests, discovered items and crafting recipes of the main game are added as well. Cleared missions raise the armor upgrade limits.
- Equipped gear, appearance, Palico gear and the hunter name are left alone.
- Items and gear types that the beta does not have are skipped. The window lists their numbers.
- Decorations slotted into imported gear are moved to your decoration box.
- If you have several characters, it asks which one to use.
- At the end it prints a line such as `Main-game gear now in the kit: Armor (male) 40/40, ...`. Please include it if you report missing gear.

**Layered gear unlocked by `5`**

| Unlocked | Condition |
|---|---|
| Armor (male and female) and weapon looks you unlocked in the main game | none |
| EX Ciel set (male and female) | Appears in the list only if [`+` Main-game monsters](#7-main-game-monsters-) is installed too |
| Kinsect looks | Only kinsects the kit character owns, and their earlier stages |

In game: **Tent > Item Box Menu > Manage Equipment > Layered Equipment**. The kinsect slot appears only when your primary or secondary weapon is an insect glaive. All of this needs a main-game save: the main game must have saved at least once on this PC.

**Undo an import:** copy the `SS4_` files from the newest folder in `_backup_save` back into the kit save folder. The window shows its path during the import.

---

## 7. Main-game monsters (+)

![Main-game monsters: put ree-pak-cli.exe and REFramework.zip into _downloads, then choose + in the menu](docs/images/07_monsters.png)

This adds ten main-game monsters to the beta. The kit contains **no monster files**. It extracts them from **your own installed copy** of Monster Hunter Wilds and converts them for the beta.

**Once, before the first time:** download two files with your browser and put them into the kit's `_downloads` folder. **Do not unzip them.**

| File | Official page | Direct link |
|---|---|---|
| `ree-pak-cli.exe` | [ree-pak-rs v0.7.2](https://github.com/eigeen/ree-pak-rs/releases/tag/v0.7.2) | [download](https://github.com/eigeen/ree-pak-rs/releases/download/v0.7.2/ree-pak-cli.exe) |
| `REFramework.zip` | [REFramework nightly 01473](https://github.com/praydog/REFramework-nightly/releases/tag/nightly-01473-c79beac7c6e7cc9b12c4931006fba33d731a5adf) | [download](https://github.com/praydog/REFramework-nightly/releases/download/nightly-01473-c79beac7c6e7cc9b12c4931006fba33d731a5adf/REFramework.zip) |

Only **exactly these versions** work. The kit checks their SHA-256 before it uses them. The same links and checksums are in `_downloads\PUT_FILES_HERE.txt`.

**Then:**

1. Finish step 3 (`1` Install) and close the game completely.
2. Choose **`+`** and wait. If the kit cannot find the main game, it asks for its folder. The window shows which monster is being worked on.
3. Start the game with `2` and open the quest counter: **Post Quest → Low Rank / High Rank → Optional Quests**. The ★9 quests of most monsters are called *Hunting Exercise: Tempered ...*; Ajarakan and the ★10 quests have titles of their own.

| Monster | Tempered ★9 | Arch-Tempered ★10 | Map |
|---|---|---|---|
| Rathalos | 109015 | | Oilwell Basin |
| Arkveld | 109011 | 109004 | Windward Plains |
| Nu Udra | 109008 | 109005 | Oilwell Basin |
| Rey Dau | 109006 | 109009 | Windward Plains |
| Uth Duna | 109007 | 109000 | Windward Plains |
| Ajarakan | 109003 | | Oilwell Basin |
| Gore Magala | 109010 | | Windward Plains |
| Seregios | 109012 | | Windward Plains |
| Mizutsune | 109014 | | Windward Plains |
| Lagiacrus | 109013 | | Oilwell Basin |

Good to know:

- The original game archives of the beta and the main game are never changed. If your game version does not match, the kit stops before installing anything.
- From REFramework, only `dinput8.dll` is installed into the beta folder, with its Loose File Loader switched on. If another version of `dinput8.dll` is already there, the kit stops and leaves it alone.
- A small REFramework plugin, `offline_lab_f62.dll`, is installed as well. It prevents a rare crash with the added textures by changing 11 bytes in the running game's memory, not on disk.
- The new quests are unlocked for you, whatever your progress in the main game is.
- Choosing `+` again checks the installed files and repairs missing or damaged ones. `7` Reset removes them.

---

## 8. Steam says "Game not released", or the game closes at once

![Steam shows Game not released: start the game with Start.cmd and 2 instead](docs/images/08_steam-error.png)

Steam withdrew access to the beta when it ended, so its **Play** button shows this window. **There is nothing to fix.** Step 3 prepared the game, so it starts with `Start.cmd` → `2`.

| What you see | What to do |
|---|---|
| `Different game version, not patching (files unchanged)` | This is not the beta version the kit supports. Verify the game files in Steam, then run `1` again |
| It worked, and now "Game not released" is back | Steam's file check or an update restored the original exe. Run `1` again |
| The game starts from **Steam's Play button** but closes at once when started from the kit | Steam still lets your account run the beta. Choose **`6`** → **`2`** (Run via Steam), then use `2` as usual |

With `Run via Steam`, the game uses your official beta save directly. You do not need `4`, and `5` and `C` change that save (after a backup).

---

## Temporary camps (C)

Sets up or removes every temporary camp in Windward Plains, Oilwell Basin and Skybound Eyrie at once. Close the game, then type `C`. It first shows how many camps are set in each region.

| Choice | What it does |
|---|---|
| **1** Set up all | Places a camp at every temporary camp spot and raises the camp limits to 13 / 8 / 10. Needs [`+`](#7-main-game-monsters-) installed first |
| **2** Remove all | Takes down every temporary camp, **including those you placed yourself**, and restores the beta's limits |

Only the kit save is changed, after a backup. If it holds several characters, the camps change for **all** of them. `7` Reset restores the limits but leaves the camps in the save, so use `C` → `2` first if you want them gone.

---

## Updating to a new version

The kit does not check for updates. New versions are posted on the [Releases](https://github.com/Mino7406/Ascendance-OBT-Expansion/releases/latest) page.

1. Close the game and choose `3` Stop, then close the kit window.
2. Extract the new ZIP to the same place as before and let it **replace** the files.
3. Run `Start.cmd` → `1` once. This is always needed if you extracted to a **new** folder, because every folder has its own certificate.

Your certificate, settings, `_downloads` and `_backup_save` are kept. If the monster files changed too, the kit asks whether to install them the next time you open it.

---

## Menu overview

| Key | Meaning |
|---|---|
| 1 | **Install**: certificate and game patch |
| 2 | **Start**: local server and hosts on, then the game. Hosts is undone when the game closes |
| 3 | **Stop**: server off, hosts undone |
| **+** | **Main-game monsters**: extract, install or repair. Needs the main game installed |
| 4 | **Beta save**: continue with your official beta character |
| 5 | **Main save**: merge main-game gear, items and money, unlock layered gear |
| **C** | **Temp camps**: set up or remove all temporary camps |
| 6 | **Launch mode**: 1 run the exe directly (default) · 2 run via Steam · 3 Steam shortcut (not recommended) |
| 7 | **Reset**: undo everything the kit changed |
| 9 | **Advanced**: 1 status · 3 time and period check · 4 log folder · 5 crash logs |

The missing numbers are not used.

---

## Troubleshooting

### Run `Diagnose.cmd` first

It checks the kit's Python, the certificate, hosts, the server, the game patch, Steam and programs that often interfere, and it suggests a fix for everything marked **[PROBLEM]**. It changes nothing. The result is copied to your clipboard and saved as `diagnose_result.txt`, with your user name removed, ready to paste when you [ask for help](#ask-for-help). It is most useful **after** you have tried to start the game.

| Problem | Solution |
|---|---|
| `The Python that comes with this kit is missing or damaged` | Extract the whole ZIP again and run `1` from there. If files disappear, check your antivirus history |
| Cannot connect, or error `R1152` keeps coming back after choosing a language | `3`, then `2`. If it stays, run `Diagnose.cmd`. Usual causes: antivirus protection of the hosts file, a VPN, a proxy or a "game booster" |
| `... is in use by another program` when you choose `2` | Another program uses port 443, for example a proxy or a web server. The window names it. Close it and choose `2` again |
| `hosts was not applied` | Your antivirus protects the hosts file. Turn that protection off for a moment and choose `2` again |
| `Could not remove the hosts entries` | Turn the hosts protection off and choose `3` again. If the entries stay, the window shows how to delete them by hand |
| The connection is lost **while playing** | The local server was closed. Start it again with `2` |
| It stopped working after a Steam update or file check | Run `1` again |
| The game closes as soon as its window appears | See [step 8](#8-steam-says-game-not-released-or-the-game-closes-at-once) |
| The **main game** shows `R1152` | The PC was probably switched off while the beta was running, so hosts was not undone. Choose `3` and click **Yes** |
| `No kit save yet` when importing | Start the game once with `2`, reach the title screen, quit, and try again |
| `No character in the kit save` with `5` | Create a character in the game or import one with `4`, then try again |
| `Could not find the main-game save` with `5` | Start the main game on this PC once and let it save |
| You used **another offline kit** before | Undo that kit with its own reset first. Then verify the beta's files in Steam, because replaced files such as `steam_api64.dll` make the game close at start. After that, run `1` here |
| Something is wrong after an import | Restore the newest folder in `_backup_save` ([step 6](#6-import-a-save-4-and-5)) |
| `+`: `Two official files are needed once` | Put both files into `_downloads` ([step 7](#7-main-game-monsters-)) |
| `+`: `SHA-256 does not match` | The file is another version or the download is incomplete. Use the links in step 7 |
| `+`: `Unrecognized dinput8.dll` | You already have another REFramework in the beta folder. Move that `dinput8.dll` somewhere else and try again |
| `+`: `Source version mismatch` | Your main game or beta is not the version this kit knows. Nothing was changed. Please wait for a new kit version |

### The gamepad does not work

This game reads gamepads only through Steam Input. The kit adds a small `winmm.dll` to the beta folder so that this works even without the main game installed.

1. Close the game, run `1` again and start with `2`.
2. Look at the gamepad lines in `Diagnose.cmd`. If another mod's `winmm.dll` is in the beta folder, the kit does not replace it.
3. In Steam → Settings → Controller, make sure Steam Input is not turned off for your type of pad.
4. Close pad converters such as DS4Windows.

Do not use `6` → `3` (Steam shortcut): most pads do not work in that mode.

### The game crashed

Choose `9` → `5`. It collects the logs of the crashed run in a ZIP on your Desktop. **Nothing is ever sent.** Do it before you play again, because the next runs overwrite the logs.

The ZIP holds the REFramework logs, the game's crash report and dumps, the list of installed `+` files, and a summary: kit version, last quest and monster, Windows version, graphics card and driver, and the state of the `+` files.

User and PC names are removed from the text logs, but **crash dumps (`.dmp`) are included as they are** and can contain personal data from the game's memory. **Do not post this ZIP publicly.** The window also shows one line with the crash address, the quest and the monster. That line is safe to copy into your post.

### Ask for help

Open an [issue on GitHub](https://github.com/Mino7406/Ascendance-OBT-Expansion/issues) and include:

- the result of `Diagnose.cmd`
- the quest you were in, or the menu number you chose
- the message you saw, if there was one

**Never post** the crash ZIP or anything from `_b\certs`.

---

## Uninstall (please do this when you are finished)

![Next time use 2, when you are finished use 7](docs/images/09_next-time.png)

**Do this before you play the next beta or the full release of Ascendance.**

1. Close the game and choose `Start.cmd` → **`7`**.
2. Type **`YES`** in capital letters.
3. Click **Yes** on the administrator prompt.
4. At the end, it asks whether to delete the **kit save** (your character) too. Type `YES` to delete it, or just press Enter to keep it. The kit backs it up to `_backup_save` before deleting. Your main-game and official beta saves are never deleted.

Camps you set up with `C`, `_backup_save` and the logs stay.

Now you can delete the `Ascendance-OBT-Expansion` folder. Keep `_backup_save` if you may want your character back.

If the reset says it could not restore the game exe, let Steam do it: right-click the beta → Properties → Installed Files → **Verify integrity of game files**.

> [!CAUTION]
> Deleting the kit folder **without** running `7` first leaves the certificate and the patched exe behind.

---

## What the kit changes on your PC

| Change | When | Undone by |
|---|---|---|
| **Local root certificate** ("MHWilds Beta Offline"), created on your PC and trusted for your Windows user, so the game accepts the local server | `1` | `7` |
| **Hosts file**: Capcom's beta server addresses, and the PlayFab and Amazon addresses the beta uses, point to your own PC | `2`, only while the game runs | Closing the game, `3` or `7` |
| **Beta exe**: 4 small patches that skip the Steam checks which stop the beta from starting now, including the check whether your account has access to the beta. The original bytes are checked first | `1` | `7` |
| `steam_appid.txt` and `winmm.dll` (gamepad fix) in the beta folder | `1` | `7` |
| **Kit save**: files named `SS4_*` in Steam's save folder for Monster Hunter Wilds. They are separate from your main-game save files | Playing, `4`, `5`, `C` | `7`, if you say so |
| Monster files, `dinput8.dll` and small REFramework scripts in the beta folder | `+` | `7` |

- **One thing `7` does not undo:** if the hosts file already sends one of these addresses somewhere else, for example because of a game booster, the kit turns that line into a comment and leaves it that way. The window lists such lines when it happens. A copy of your hosts file from before is in `_b\tools\hosts.bak_offline`.
- The kit does not change the files of the main game or its save. It only reads them.
- The source code of both DLLs comes with the kit: [`winmm.dll`](_b/steam_input_fix) and [`offline_lab_f62.dll`](_b/texture_close_fix).
- The local server listens on port 443 of your PC while it runs. Click **Cancel** on the firewall window and other computers cannot reach it.

> [!CAUTION]
> **Never share the files in `_b\certs`.** They contain the private key of the certificate your PC trusts.

---

## Credits and license

This is a project of its own. It builds on the work of others:

- Original project: [OranImp/mhwilds-offline-lab](https://github.com/OranImp/mhwilds-offline-lab) by **OranImp** (MIT)
- Certificate fix for error R1152 in the original project: [lantinxin](https://github.com/lantinxin/mhwilds-offline-lab)
- Korean kit, from which this project was made: [Mino7406/mhwilds-offline-lab_KOR](https://github.com/Mino7406/mhwilds-offline-lab_KOR) by **Mino7406** (MIT)
- Save encryption, ported to Python: [MandarinJuice](https://github.com/Mi5hmasH/MandarinJuice) by **Michał Gębicki** (MIT)
- External tools, not included: [REFramework](https://github.com/praydog/REFramework) by **praydog** and [ree-pak-rs](https://github.com/eigeen/ree-pak-rs) by **eigeen**

License: [MIT](LICENSE). Bundled Python and other third-party software: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Monster Hunter is a trademark of Capcom. The game itself is not included.
