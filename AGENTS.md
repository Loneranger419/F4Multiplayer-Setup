# Fallout 4 co-op setup (F4Multiplayer) — agent instructions

This repo is for an AI agent (or a person) setting up Fallout 4 for co-op with **F4Multiplayer**, so that every
player ends up with the same game version and the same mods. It records a setup that was done and verified on
one PC in December 2026. Hand it to your agent and ask it to bring your game to the same state.

Everything here is for the **Steam** version of Fallout 4 on Windows. Game Pass / Microsoft Store and Epic are not
supported by F4SE, so they can't run this.

## Where things are

This repo is kept apart from the game: clone it anywhere, not into the Fallout 4 folder. The launcher finds the
game through Steam.

| Path | Read it when |
|---|---|
| `AGENTS.md` | Always: rules for the agent and the target state (this file) |
| [`README.md`](README.md) | The overview for people; keep it in step when the docs or the launcher change |
| [`docs/setup.md`](docs/setup.md) | Installing or updating: mod list, game settings, install steps, verify, launcher swap, graphics, undo |
| [`docs/launcher.md`](docs/launcher.md) | Checking for or installing updates, or changing the launcher's code: the window, terminal options, what an install does, `local/`, versioning rules |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | The game hangs, crashes or a plugin doesn't load |
| [`docs/playing.md`](docs/playing.md) | Hosting or joining a session; which other mods to hold off on |
| [`docs/build.md`](docs/build.md) | The user asks for a character build or which perks to take (settlement leader rifleman) |
| [`docs/pipboy-app.md`](docs/pipboy-app.md) | The user asks about Bethesda's Pip-Boy phone app or a second screen |
| [`docs/history.md`](docs/history.md) | Context: how the original PC got to this state |
| `launch.bat`, `launch.sh` | What users start: they find Python and run the launcher (and set up `.venv` if `requirements.txt` ever lists packages) |
| `f4m.py`, `launcher.pyw`, `f4msetup/` | The launcher (Python 3.9+, standard library only): `python f4m.py` opens the window, `python f4m.py --check` prints the status |
| `tests/` | The launcher's unit tests: `python -m unittest discover -s tests -t tests` |
| `local/`, `.venv/` | This PC's settings, backups and log, written by the launcher, and its Python packages if any. **Never committed** (`.gitignore`) |

## Rules for the agent

- **Ask before downloading, deleting or overwriting.** Show the user what will be removed (path, size) first.
  Before deleting a folder recursively, check it for junctions/symlinks (a recursive delete follows them).
- **Nexus Mods needs the user's login** and refuses automated fetches (HTTP 403). Download through the user's own
  logged-in browser (for example Claude in Chrome), using **Manual download**, **one file at a time**: Chrome
  shows a save prompt per file, and if several downloads start at once, it may keep only the first and drop the
  rest. Wait until each file is saved in the Downloads folder (not `.tmp` / `.crdownload`) before starting the next.
- Don't use the Nexus **"Mod manager download"** button unless you've checked which program handles `nxm://`
  links on this PC; it may hand the file to an unrelated mod manager.
- **Check each mod's Nexus page for game-version support before installing it.** F4SE plugins (`.dll`) built for
  an older game version (1.10.163 "OG" or 1.10.984 "NG") either don't load or crash on 1.11.240 ("AE").
- **Install the newest version of each mod**, not a pinned one, and keep the group on the same F4Multiplayer
  version. `python f4m.py --check` shows what's out of date and changes nothing.
- Extract each archive into its own new, empty folder outside the game folder, look at what's in it, then copy
  only the files that belong in the game. Verify the copy (file hashes) afterwards.
- Don't hand the user a "done" until you've checked: the game version, the files in place, and (after the user
  launches once) the logs listed under [Verify](docs/setup.md#3-verify).
- **Updating a mod that's already installed:** prefer the launcher's installer (`python f4m.py --update`, or the
  window) over copying files by hand. It refuses archives whose layout it doesn't know, backs up what it
  replaces, keeps the user's settings files and can undo. It installs only after the user agrees; don't pass
  `--yes` unless the user asked for that update.
- When changing the launcher, follow [docs/launcher.md](docs/launcher.md#for-changes-to-the-code): bump the version
  numbers, keep it standard-library only, run the tests, and never point a test at the real game folder. Never
  commit `local/`.
- **A published GitHub release is offered to every user's launcher as an update.** Tag it `v` + `__version__`,
  and ask the user before publishing one (see [Releases](docs/launcher.md#releases)).

## Target state

| Item | Value |
|---|---|
| Game | Fallout 4, Steam, runtime **1.11.240** (`Fallout4.exe` file version `1.11.240.0`) |
| DLC | All 6 official DLC + the 9 free Creation Club items that ship with the game (UFO4P needs them all) |
| Launch | Always via `f4se_loader.exe` in the game folder, never Steam's Play button (unless the [launcher swap](docs/setup.md#optional-make-steams-play-button-start-f4se) is done) |
| Mod manager | None: files copied straight into the game folder (Mod Organizer 2 would also work) |
| Mods | F4SE, Address Library, F4Multiplayer, UFO4P, Addictol + Crash Logger, High FPS Physics Fix, MCM: details in the [mod list](docs/setup.md#mod-list). **Not** Buffout 4 |
| Display | Borderless windowed: exclusive fullscreen hangs at startup with this mod set |

To get there, follow [docs/setup.md](docs/setup.md) from step 1.
