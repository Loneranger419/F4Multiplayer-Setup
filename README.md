# F4Multiplayer-Setup

A tested setup for playing **Fallout 4 co-op** with [F4Multiplayer](https://www.nexusmods.com/fallout4/mods/109812),
so everyone in the group ends up with the same game version and the same mods. It contains:

- **A setup guide**: which mods to install and where their files go, the game settings that matter, how to clean
  up a game that was modded or downgraded before, and how to check it all worked.
- **An update checker**: a PowerShell script that compares your installed mods with the newest files on Nexus Mods
  and checks the game itself (pending Steam update, F4SE and Address Library matching the game version).
- **Notes** from real sessions: troubleshooting, hosting and joining, a co-op character build, and the Pip-Boy app.

The guide is written so you can hand it to an AI coding agent (Claude Code, Codex and others read `AGENTS.md`)
and ask it to bring your game to the same state. It works just as well read by a person.

This repo contains no mod files. You download each mod yourself from Nexus Mods.

## Requirements

- Fallout 4 from **Steam** on Windows. Game Pass / Microsoft Store and Epic versions can't run F4SE, so they
  can't run this setup.
- All six official DLC (the free Creation Club items come with the game). The Unofficial Fallout 4 Patch needs them.
- A Nexus Mods account, to download the mods.
- Windows PowerShell 5.1 (built into Windows) or PowerShell 7, for the update checker.

## Quick start

1. Clone or download this repo anywhere **outside** the Fallout 4 folder.
2. Follow [docs/setup.md](docs/setup.md) from step 1, or ask your agent to follow [AGENTS.md](AGENTS.md).
3. Check for mod updates whenever you like:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\check-mod-updates.ps1
   ```

   The first run asks a few questions: it finds the game through Steam and asks you to confirm it, and asks the
   versions of two mods whose files don't record them. The answers go in `settings.json`, which stays on your PC
   (git ignores it). See [docs/scripts.md](docs/scripts.md) for the options.

Everyone in a session needs the **same F4Multiplayer version**. When the checker shows an F4Multiplayer update,
the whole group updates.

## Documentation

| Document | What's in it |
|---|---|
| [AGENTS.md](AGENTS.md) | Rules for an agent doing the setup, and the target state |
| [docs/setup.md](docs/setup.md) | Mod list, game settings, install steps, verifying, optional extras, undo |
| [docs/scripts.md](docs/scripts.md) | The update checker, its settings file, and how the scripts are versioned |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Startup hangs, crashes, plugins that don't load |
| [docs/playing.md](docs/playing.md) | Hosting and joining a session, and mods to hold off on |
| [docs/build.md](docs/build.md) | A co-op character build: settlement leader rifleman |
| [docs/pipboy-app.md](docs/pipboy-app.md) | Bethesda's Pip-Boy phone app with F4Multiplayer |
| [docs/history.md](docs/history.md) | How the original PC got to this state |

## Status

The setup was verified on one PC in December 2026, on game version 1.11.240, and played in co-op sessions.
F4Multiplayer itself is an alpha: back up your saves or start a fresh character.

This is an unofficial community guide. It isn't affiliated with Bethesda, the F4Multiplayer authors or the
authors of the other mods. Report problems with a mod to that mod's author, and problems with this guide or the
scripts here.

## License

[MIT](LICENSE). The mods it points to have their own licenses and permissions; see each mod's Nexus page.
