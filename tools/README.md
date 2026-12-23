# Maintainer tools

Not part of the release ZIP. Python 3.11 or newer and git are needed; nothing here starts the game or changes hosts, certificates or saves.

| Task | Command |
| --- | --- |
| Take over fixes from the Korean kit | `powershell -ExecutionPolicy Bypass -File tools\import_from_kor.ps1 -Kor <folder of the Korean repository>` |
| Test | `python -B tests\kit_test.py` and `python -B tests\tools_test.py` |
| Test the `[+]` content on this PC (needs the beta and the main game, writes only to a temporary folder) | `python -B tests\content_test.py --game <beta game folder>` |
| Build the ZIP | `powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -RequireDocs` |

## Import

`-Ref <branch, tag or commit>` picks the version (default: what is checked out there). Every changed file is turned into English
(`transform.py`, `ps_english.ps1`) and merged with this repository: the last import is the common base, so what was changed or
removed here stays. The tool lists

- `merged`: the change is in
- `left out`: the Korean kit changed code this edition does not have, nothing to do
- `[LOOK]`: both sides changed the same lines (search for `<<<<<<<`), or a check failed

It stops before writing anything when this repository has uncommitted changes or a Korean text has no English next to it.
It never touches `README.md`, `docs/`, `NEXUS_PAGE.md`, `NAME.txt`, `tools/` or `tests/`.
`-Mark` only records a version as imported. `imported_from.json` is that record.

## Name

The title, the short name and the file name are written in `NAME.txt` only. Menu, scripts and ZIP read it there.

## Release

The version is in `VERSION`. The ZIP goes to `dist\`. `bundle.json` lists the Python files that are packed with it (source, size,
SHA-256); `-Fetch` downloads them once into `tools\_bundle`. `-NoBundle` builds a test folder without them, which is no release.
`check.py` stops the build with file and line at: Korean, Chinese or Japanese text, a network client, updater, crash log sending,
Steam emulator, archives inside the ZIP, undefined names, scripts that do not parse.
