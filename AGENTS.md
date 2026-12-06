# Fallout 4 co-op setup (F4Multiplayer) — agent instructions

This repo is for an AI agent (or a person) setting up Fallout 4 for co-op with **F4Multiplayer**, so that every
player ends up with the same game version and the same mods. It records a setup that was done and verified on
one PC in December 2026. Hand it to your agent and ask it to bring your game to the same state.

Everything here is for the **Steam** version of Fallout 4 on Windows. Game Pass / Microsoft Store and Epic are not
supported by F4SE, so they can't run this.

## Where things are

This repo is kept apart from the game: clone it anywhere, not into the Fallout 4 folder. The scripts find the game
through Steam.

| Path | Read it when |
|---|---|
| `AGENTS.md` | Always: rules for the agent and the target state (this file) |
| [`README.md`](README.md) | The overview for people; keep it in step when the docs or scripts change |
| [`docs/setup.md`](docs/setup.md) | Installing or updating: mod list, game settings, install steps, verify, launcher swap, graphics, undo |
| [`docs/scripts.md`](docs/scripts.md) | Checking for updates, or changing the scripts: options, `settings.json`, versioning rules |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | The game hangs, crashes or a plugin doesn't load |
| [`docs/playing.md`](docs/playing.md) | Hosting or joining a session; which other mods to hold off on |
| [`docs/build.md`](docs/build.md) | The user asks for a character build or which perks to take (settlement leader rifleman) |
| [`docs/pipboy-app.md`](docs/pipboy-app.md) | The user asks about Bethesda's Pip-Boy phone app or a second screen |
| [`docs/history.md`](docs/history.md) | Context: how the original PC got to this state |
| `scripts/` | `check-mod-updates.ps1` and the shared `Common.ps1` (see `docs/scripts.md`) |
| `settings.json` | This PC's settings, written by the scripts on their first run. **Never committed** (`.gitignore`) |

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
  version. `scripts/check-mod-updates.ps1` shows what's out of date.
- Extract each archive into its own new, empty folder outside the game folder, look at what's in it, then copy
  only the files that belong in the game. Verify the copy (file hashes) afterwards.
- Don't hand the user a "done" until you've checked: the game version, the files in place, and (after the user
  launches once) the logs listed under [Verify](docs/setup.md#3-verify).
- When changing the scripts, follow the versioning rules in [docs/scripts.md](docs/scripts.md#versioning) and test
  on both Windows PowerShell 5.1 and PowerShell 7. Never commit `settings.json`.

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
