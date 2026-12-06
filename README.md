# F4Multiplayer-Setup

A tested setup for playing **Fallout 4 co-op** with [F4Multiplayer](https://www.nexusmods.com/fallout4/mods/109812),
so everyone in the group ends up with the same game version and the same mods. It contains:

- **A setup guide**: which mods to install and where their files go, the game settings that matter, how to clean
  up a game that was modded or downgraded before, and how to check it all worked.
- **A launcher**: one small Python program that checks your mods against the newest versions, asks whether to
  install the updates, checks the game's settings and has a Play button that starts the game with F4SE.
- **Notes** from real sessions: troubleshooting, hosting and joining, a co-op character build, and the Pip-Boy app.

The guide is written so you can hand it to an AI coding agent (Claude Code, Codex and others read `AGENTS.md`)
and ask it to bring your game to the same state. It works just as well read by a person.

This repo contains no mod files. The launcher takes F4Multiplayer and Addictol from their authors' GitHub
releases; you download the other mods yourself from Nexus Mods.

![The launcher: one update waiting, a Play button, the mod list and the game checks](docs/launcher.png)

## Requirements

- Fallout 4 from **Steam**. Game Pass / Microsoft Store and Epic versions can't run F4SE, so they can't run
  this setup. Tested on Windows 11; the launcher is written for Linux with Proton too, but that's untested.
- All six official DLC (the free Creation Club items come with the game). The Unofficial Fallout 4 Patch needs them.
- A Nexus Mods account, to download the mods.
- [Python](https://www.python.org/downloads/) 3.9 or newer, for the launcher. It needs no extra packages.

## Quick start

1. Download the newest [release](https://github.com/Loneranger419/F4Multiplayer-Setup/releases/latest)
   ("Source code (zip)") and unpack it anywhere **outside** the Fallout 4 folder, or clone this repo.
2. Follow [docs/setup.md](docs/setup.md) from step 1, or ask your agent to follow [AGENTS.md](AGENTS.md).
3. From then on, start the game with the launcher:

   - **Windows**: double-click `launch.bat`
   - **Linux**: run `./launch.sh`

   It finds the game through Steam (the first start asks you to confirm the folder), checks for updates, and
   asks before installing anything. Replaced files are backed up and an install can be undone. Your settings
   stay on your PC in `local/`, which git ignores. `launch.bat --check` (or `./launch.sh --check`) prints the
   same check in a terminal. It also tells you when a new version of the launcher itself is out, and updates
   itself when you agree. See [docs/launcher.md](docs/launcher.md) for everything it does.

Everyone in a session needs the **same F4Multiplayer version**. When the launcher shows an F4Multiplayer update,
the whole group updates.

## Documentation

| Document | What's in it |
|---|---|
| [AGENTS.md](AGENTS.md) | Rules for an agent doing the setup, and the target state |
| [docs/setup.md](docs/setup.md) | Mod list, game settings, install steps, verifying, optional extras, undo |
| [docs/launcher.md](docs/launcher.md) | The launcher: the window, terminal options, what an install does, how it's versioned |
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
launcher here.

## License

[MIT](LICENSE). The mods it points to have their own licenses and permissions; see each mod's Nexus page.
