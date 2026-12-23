// English wording of the README pictures. Layout: cards.html. PNG files: render.ps1
// Copy menu and window text exactly from Start.cmd, _kit/kit/*.ps1 and _b/tools/*.py.
// No real versions, sizes, save numbers, user names or paths.

// The name of the kit is only here, as in NAME.txt: SHORT is the menu title, FILE the folder and ZIP name.
const NAME = { SHORT: 'Ascendance OBT Expansion', FILE: 'Ascendance-OBT-Expansion' };

const TEXT = {
  lang: 'en',

  // same as the main menu in Start.cmd
  menu: {
    title: `${NAME.SHORT}  vX.Y.Z`,
    status: {
      1: 'Status:  server off   |   hosts off (only while playing)   |   certificate not set',
      2: 'Status:  server off   |   hosts off (only while playing)   |   certificate OK',
    },
    rows: [
      '■ Game',
      ['1', 'Install', 'make certificates, trust certificate, patch game'],
      ['2', 'Start', 'fake server + hosts on, launch game (hosts cleared when game closes)'],
      ['3', 'Stop', 'stop fake server + restore hosts'],
      '',
      ['+', 'Main-game monsters', 'Extract from main game / install or repair (requires Monster Hunter Wilds)'],
      '',
      '■ Save',
      ['4', 'Beta save', 'continue with your official-beta character'],
      ['5', 'Main save', 'merge main-game gear, items, money and unlock layered gear (main save untouched)'],
      ['C', 'Temp camps', 'set up or remove every temporary camp in the three regions'],
      '',
      '■ Settings',
      ['6', 'Launch mode', 'now: Run exe directly (default)'],
      ['7', 'Reset', 'undo everything this tool changed (do this before the next beta or full release)'],
      ['9', 'Advanced', 'detailed status / time and period / log folder / crash logs'],
    ],
    prompt: 'Choose a number, + or C:',
  },

  cards: {
    '00_how-it-works': {
      title: 'How does it work?',
      game: 'Game',
      closed: 'Capcom beta server',
      closed_note: '(shut down)',
      with_kit: '▼ With this kit ▼',
      local: 'A local server on your own PC',
      local_note: 'replays responses recorded during the beta',
      yes1: 'Offline solo play (character creation, lobby, quests, saving)',
      yes2: 'Continue your beta save',
      yes3: 'Bring in main-game gear, items and layered looks',
      yes4: 'Hunt 10 main-game monsters (main game required)',
      no1: 'Multiplayer',
    },

    '02_download': {
      title: 'Download and extract',
      url: 'github.com/Mino7406/Ascendance-OBT-Expansion/releases',
      page: `<b style="font-size:17px">vX.Y.Z</b><span class="tag">Latest</span>
        <div style="margin-top:4px"><small>▼</small> <b>Assets</b></div>
        <div class="asset hit">📦 <a>${NAME.FILE}-vX.Y.Z.zip</a></div>
        <div class="asset">📄 <a>Source code (zip)</a></div>`,
      tree: [
        `${NAME.FILE}\\`,
        ' ├ _b',
        ' ├ _downloads',
        ' ├ _kit',
        ' ├ _runtime',
        ' ├ docs',
        ' ├ README.md, LICENSE, ...',
        ' ├ <mark>Start.cmd</mark>     <em>&lt;- the only file you need</em>',
        ' └ Diagnose.cmd  <em>&lt;- if something fails</em>',
      ],
      note: '① Download <b>…-vX.Y.Z.zip</b> under <b>Assets</b>, not the source code &nbsp; ② Right-click it → <b>Extract All</b> &nbsp; ③ Keep the folder somewhere simple, such as the Desktop. Do not put it in the game folder.',
    },

    '03_install': {
      title: 'Install (Start.cmd → 1)',
      win_title: 'Security Warning',
      win_text: 'Do you want to install this certificate?',
      yes: 'Yes',
      no: 'No',
      result: [
        '  [5/5] Patching the game exe (Steam check bypass)',
        ['dim', '    <span class="hit">Game patched: 4 spots changed</span>'],
        ['dim', '    created steam_appid.txt = 2246340'],
      ],
      result_note: 'This means it worked. If the game is already patched, <b>0 spots changed</b> is normal.',
      note: 'Double-click <b>Start.cmd</b> → type <b>1</b>, press Enter → click <b>Yes</b> on the certificate window.<br>You return to the menu when it is done. <b>Leave the window open.</b>',
    },

    '04_run': {
      title: 'Play (Start.cmd → 2)',
      uac_title: 'User Account Control',
      uac_text: 'Do you want to allow this app to make changes to your device?',
      yes: 'Yes',
      no: 'No',
      fw_title: 'Windows Security Alert',
      fw_text: 'Windows Defender Firewall has blocked some features of this app.',
      fw_allow: 'Allow access',
      fw_cancel: 'Cancel',
      note: 'Administrator prompt: <b>Yes</b> (every time; hosts is undone when you close the game) · Firewall: <b>Cancel</b><br>From now on you only need <b>2</b>. When you are done playing, use <b>3</b> to stop the server.',
    },

    '05_first-screen': {
      title: 'First launch (game language: English)',
      country: 'Country/Region',
      row1: '...', row2: '...', picked: 'Your country',
      country_note: 'Set the in-game language to <b>English</b>.<br>Choose your country and confirm.',
      terms: 'Terms screen: three buttons',
      left: 'Left',
      left_note: 'quits',
      middle: 'Middle',
      middle_note: 'click this',
      right: 'Right',
      right_note: 'agreement',
      terms_note: 'On the terms screen, click the <b>middle</b> button. The left one closes the game.<br><br>Then create a character (or <b>import a save, step 6</b>) → lobby → play 🎉',
    },

    '06_save': {
      title: 'Import a save (4 beta · 5 main game)',
      console: [
        ['cy', '=== Import main-game save (merge gear, items, money) ==='],
        ['dim', '  ...'],
        '  Import the main-game save? (y/n): <b class="hit">y</b>',
        ['dim', '  ...'],
        '  - Item box: 120 new items, 15 increased',
        '  - Gear added: Armor (female) 40, Armor (male) 40,',
        '    Kinsect 5, Talisman 60, Weapon 30',
        '  - Main-game gear now in the kit: Armor (male) 40/40, ...',
        '  - Decoration box: 80 new decorations, 10 increased',
        '  - Layered armor: 200 male, 200 female newly unlocked',
        '  - Kinsect looks: 12 newly unlocked',
        ['dim', '  ...'],
        ['gr', '  [OK]   Import done. ...'],
      ],
      beta: '<h3>4 Beta save</h3>Brings over your <b>whole character</b> from the official beta',
      main: '<h3>5 Main save</h3><b>Merges</b> main-game gear, decorations, items and money into the kit character (adds only what is missing) and unlocks layered gear',
      both: 'Want both? Do <b>4 first, then 5</b>.',
      first: 'First',
      first_note: 'Start the game once with 2, reach the title screen, quit. Then, <b>with the game closed</b>, 4 or 5 → <b>y</b>',
      safe: 'Safe',
      safe_note: 'The main-game save is only read. The kit save is backed up to <b>_backup_save</b> first.',
    },

    '07_monsters': {
      title: 'Main-game monsters (Start.cmd → +)',
      url: 'Download these two files in your browser',
      file1: '📦 <b>ree-pak-cli.exe</b><br><small>github.com/eigeen/ree-pak-rs · release v0.7.2</small>',
      file2: '📦 <b>REFramework.zip</b> <small>(do not extract it)</small><br><small>github.com/praydog/REFramework-nightly · nightly-01473</small>',
      tree: [
        `${NAME.FILE}\\`,
        ' ├ <mark>_downloads</mark>',
        ' │   ├ <mark>ree-pak-cli.exe</mark>',
        ' │   └ <mark>REFramework.zip</mark>',
        ' └ Start.cmd',
      ],
      console: [
        ['cy', '=== Install or repair additional content ==='],
        ['dim', '  ...'],
        '  Tempered Rathalos ★9 (109015)  ·  <span class="gr">installed</span>',
        '  Tempered Arkveld ★9 (109011) · Arch-Tempered ★10 (109004)  ·  <span class="ye">to install</span>',
        ['dim', '  ...'],
        ['gr', '  [OK]   Additional content verified'],
      ],
      note: 'Close the game, press <b>+</b>, and wait. Monster files are extracted from <b>your own</b> installed copy of Monster Hunter Wilds.<br>Then start with <b>2</b> and look under <b>High Rank</b> at the quest counter.',
    },

    '08_steam-error': {
      title: 'Steam says &quot;Game not released&quot;',
      error: 'An error occurred while launching this game: Game not released',
      close: 'Close',
      why: 'Steam withdrew access to the beta when it ended, so its own <b>Play</b> button shows this window.',
      fix: 'Fix',
      fix_note: '<b>Nothing to fix.</b> Start the game with <b>Start.cmd → 2</b> instead (step 1 already patched it).',
    },

    '09_next-time': {
      title: 'Next time / When you are finished',
      again: 'Playing again',
      again_note: 'Do this every time. Use 3 to stop when you are done.',
      done: 'Finished with the kit (important)',
      done_note: 'Undoes the server, hosts, certificate, game exe and [+] files',
      save_note: 'At the end it asks whether to delete the <b>kit save</b> (your character) too. Just press Enter to keep it.',
      warning: 'Warning',
      warning_note: "holds this PC's private certificate key. Never send those files to anyone.",
    },
  },
};
