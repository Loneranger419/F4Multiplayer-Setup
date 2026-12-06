# The launcher: updates, checks, Play

Part of [F4Multiplayer-Setup](../AGENTS.md). One Python program that checks the mods for updates, offers to
install them, checks the game's settings and starts the game with F4SE. It needs **Python 3.9 or newer** and
nothing else: no packages to install.

![The launcher window](launcher.png)

## Starting it

| How | What you get |
|---|---|
| Double-click `launch.bat` (Windows) | The window, without a console |
| `./launch.sh` (Linux) | The window |
| `launch.bat --check` or `./launch.sh --check` | The same check as text in the terminal |

The launch scripts look for a Python that's new enough and say what to do when there isn't one. Options after
the script's name are passed on (see [Terminal mode](#terminal-mode)). Without the scripts, `python f4m.py` does
the same, and double-clicking `launcher.pyw` opens the window on Windows.

On Linux, Tkinter is often a separate package (`python3-tk` on Debian/Ubuntu, `python3-tkinter` on Fedora);
`launch.sh` tells you when it's missing. The terminal mode works without it.

The launcher needs no Python packages today. If a later version does, they'll be listed in `requirements.txt`,
and the launch scripts will then create a `.venv` folder next to themselves, install the packages there and
start the launcher from it. Nothing is ever installed into your system Python.

The first start finds Fallout 4 through Steam's library list and shows it with your Downloads folder to confirm.
After that it asks nothing unless the game folder moves or a new version of the launcher adds a setting.

## The window

- **The banner** at the top says the one thing that matters now: an update to install (with **Install update** and
  **Not now**), a problem that will stop the game, or that everything is ready.
- **PLAY** starts the game with F4SE: through Steam when the
  [launcher swap](setup.md#optional-make-steams-play-button-start-f4se) is in place (so the Steam overlay and
  invites work), otherwise with `f4se_loader.exe`. When something needs attention it says so underneath and asks
  before starting.
- **Mods** lists every mod of the [mod list](setup.md#mod-list): installed version, newest version, release date,
  and one button per row when there's something to do.
  - **Update / Install**: the file is ready. For F4Multiplayer and Addictol it comes straight from the authors'
    GitHub releases and its checksum is verified.
  - **Get from Nexus**: the other mods are only on Nexus Mods, which needs your login. The button opens the mod's
    files page; choose **Manual download**. The launcher watches the Downloads folder and the button turns into
    **Install** when the file has arrived. Nothing is downloaded from Nexus behind your back.
  - **Which version?**: only if a mod's version can't be worked out (see [How versions are read](#how-versions-are-read)).
- **Game checks** shows what would stop the game from running right, worst first, each with a button that fixes
  it where a fix is safe: a pending Steam update, F4SE or Address Library not matching the game version, missing
  DLC, the launcher swap undone by Steam, the Unofficial Patch not enabled, plugin loading off, exclusive
  fullscreen, loose files not enabled. It also points to the newest crash log.
- **Activity** is what the launcher did, also kept in `local/launcher.log`.
- **More** opens the game, logs, saves and backups folders, backs up the saves, installs a mod from a file you
  choose, undoes the last mod install, and opens the settings.
- **↑ Launcher x.y.z** appears top right when a newer version of the launcher itself is out (see
  [Updating the launcher](#updating-the-launcher)).

Nothing is installed or fixed while Fallout 4 is running.

## What installing does

1. The archive is unpacked into a new, empty folder outside the game.
2. Every file in it is matched against that mod's rules (`f4msetup/mods.py`): where it goes, or that it's to be
   ignored (readme, source code, installer scripts). **A file the rules don't cover stops the install** before
   anything is copied, so a changed archive layout can't put files in the wrong place.
3. You're shown what will be replaced, added and kept, and asked.
4. Files being replaced are copied to `local/backups/` first. Your own settings files (`.ini`, `.toml`) that
   already exist are kept, not replaced.
5. Each file is copied next to its target, checked by SHA-256, then swapped in. If any step fails, everything is
   put back.
6. **More → Undo last mod install** restores the backup and removes the files the install added. The three newest
   backups per mod are kept.

An F4SE update also refreshes the launcher swap, which is a copy of the F4SE loader.

## Updating the launcher

Each check also asks GitHub for this project's newest release. When it's newer than the launcher you have, a
**↑ Launcher x.y.z** button appears top right; it shows what's new and offers **Update and restart**:

1. The release's source zip is downloaded from GitHub and unpacked into a work folder in `local/`.
2. The version inside it must be the one the release announced, or nothing is changed.
3. Every launcher file that differs is replaced, after a copy of the old one is saved in
   `local/backups/launcher/` (the three newest updates are kept). Old code files the new version no longer has
   (in `f4msetup/` and `tests/`) are removed; any other file you put in the folder stays.
4. If anything fails, the old files are put back.
5. The launcher restarts as the new version.

`local/` (settings, backups, log) and `.venv/` are never touched. GitHub's source zips carry no checksum: the
download comes over HTTPS from GitHub, every file in the zip has its own CRC, and the version check above catches
a wrong file.

A copy cloned with git is never changed this way: the button then says to run `git pull`.

In the terminal, `--check` mentions a launcher update and `--self-update` installs it.

Versions up to 2.0.0 can't update themselves: download 2.1.0 or newer from the
[releases page](https://github.com/Loneranger419/F4Multiplayer-Setup/releases) once, unpack it over the old folder
(your `local/` folder stays), and it takes care of itself from then on.

## Terminal mode

```
python f4m.py --check
python f4m.py --update
python f4m.py --update --yes --play
```

| Option | What it does |
|---|---|
| `--check` | Print the status and exit |
| `--update` | Check, list what can be installed, ask, install. Mods that need a Nexus download are listed with their link |
| `--yes` | With `--update` or `--self-update`: don't ask |
| `--self-update` | Update the launcher itself to its newest release, then exit (a git clone says to run `git pull`) |
| `--play` | Start the game (after the check or update, if given) |
| `--game-dir <path>` | Use another Fallout 4 folder for this run (not saved) |
| `--version` | Print the launcher's version |

Exit code 0 = all good, 1 = an update is available or a check failed, 2 = the check itself failed (offline, no
usable settings).

## How versions are read

- Most mods: from the DLL's version record, read straight from the file (works on any OS).
- Address Library: by the `version-<game version>.bin` file being present.
- **Unofficial Patch and MCM** carry no exact version in their files (UFO4P's plugin says "2.2.2" for 2.2.2a). The
  launcher matches the file's build date against the upload dates on Nexus: the installed version is the first
  upload made after the file was built. The result is remembered in the settings with the file's size and date,
  so it's known offline too and worked out again when the file changes.
- Newest versions come from Nexus Mods' public API (no login or key) and, for F4Multiplayer and Addictol, the
  GitHub releases API.

## Files on this PC

Everything the launcher writes about this PC is in `local/`, which git ignores:

| Path | What |
|---|---|
| `local/settings.json` | Game folder, Downloads folder, remembered mod versions |
| `local/backups/<time>_<mod>_<from>_to_<to>/` | Files replaced by an install, with a `manifest.json` |
| `local/backups/config/` | A copy of each game settings file before a fix changed it |
| `local/backups/saves/` | Save backups from **More → Back up saves now** (the five newest) |
| `local/backups/launcher/` | The launcher's own files from before each of its updates (the three newest) |
| `local/launcher.log` | Installs, fixes and failures |

Outside `local/` it changes only the files of the mods it installs and the game settings a fix button names. It
never deletes saves, and downloads nothing except a GitHub release you agreed to install.

## Linux and Steam Deck

The code is written for Linux with Proton as well: it reads Steam's library list, looks for the game's settings
in the Proton prefix (`steamapps/compatdata/377160/pfx/...`), treats file names case-insensitively and starts the
game through Steam. **It has only been tested on Windows 11.** On Linux, Steam has to start `f4se_loader.exe`
(the launcher swap does that), and `.7z` archives need `bsdtar` or `7z` installed.

## For changes to the code

| File | What it is |
|---|---|
| `launch.bat`, `launch.sh` | Launch scripts: find Python, set up `.venv` when `requirements.txt` lists packages, start an entry point |
| `f4m.py`, `launcher.pyw` | Entry points |
| `f4msetup/__init__.py` | Version numbers |
| `f4msetup/mods.py` | The mod list: where versions come from, install rules per mod |
| `f4msetup/sources.py` | Nexus and GitHub APIs, downloads |
| `f4msetup/installer.py` | Unpack, plan, copy with backup, undo |
| `f4msetup/checks.py` | Game checks and their fixes, the launcher swap |
| `f4msetup/selfupdate.py` | The launcher's check for its own releases, and replacing its own files |
| `f4msetup/steam.py`, `versions.py`, `game.py`, `settings.py` | Finding the game, reading versions, starting it, the settings file |
| `f4msetup/core.py` | Puts it together; the window and the terminal mode both call it |
| `f4msetup/gui.py`, `cli.py` | The window and the terminal mode |
| `tests/` | Unit tests against a fake game folder |

Run the tests with `python -m unittest discover -s tests -t tests`. They build a fake game in a temp folder and
never touch the real one or the network.

Standard library only: don't add a dependency without a real need. If one is added, pin it in `requirements.txt`
(`name==1.2.3`); the launch scripts install it into `.venv` on the next start. `launch.bat` is stored with CRLF
line endings and `launch.sh` with LF (see `.gitattributes`); keep them that way when editing them. `launch.bat`
runs the launcher from one parenthesized block, which cmd reads whole, because `--self-update` can replace the
batch file while it runs.

When a mod's archive layout changes, the install stops with the list of files it doesn't know. Add a rule (or an
ignore pattern) for them in `f4msetup/mods.py` and a test in `tests/test_install.py`.

### Versioning

`f4msetup/__init__.py` sets two numbers:

- `__version__`: the launcher's version (semantic versioning). Bump it with every change to the code.
- `SETTINGS_SCHEMA`: the settings file's layout. Bump it by 1 when a setting is added, removed, renamed or changes
  meaning. In `f4msetup/settings.py`, add the setting to `NEW_IN` with the schema that introduced it (the window
  then marks it NEW and asks only about that) and add a migration step for renames and removals.

`local/settings.json` records `schemaVersion` and `writtenBy`. A file from an older version is migrated and the
new settings are shown for confirmation. A file from a newer version makes the launcher stop and ask for an
update instead of guessing.

### Releases

Every copy of the launcher offers itself the newest GitHub release, so a release reaches everyone:

- Tag the commit on `main` as `v` + `__version__` (for example `v2.1.0`); the two must match, or the update is
  refused.
- Publish it as a full release. Drafts and pre-releases are skipped: GitHub's "latest release" leaves them out.
- What gets installed is GitHub's source zip of that tag, so everything the launcher needs must be committed.
- Start the release notes with what changed for players; the launcher shows them before updating.

Version 1 was a pair of PowerShell scripts with `settings.json` in the repo root; that file is read once, saved as
`local/settings.json` and removed.
