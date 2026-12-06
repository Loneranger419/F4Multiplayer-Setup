# Setup: mod list, game settings and install steps

Part of [F4Multiplayer-Setup](../AGENTS.md). Read the [rules for the agent](../AGENTS.md#rules-for-the-agent) first.

"Game" = the Fallout 4 install folder (the one with `Fallout4.exe`); "Data" = `Game\Data`.

## Mod list

Install in this order.

| # | Mod | Nexus | File to download | Installed 5 Dec 2026 | Where its files go |
|---|---|---|---|---|---|
| 1 | Fallout 4 Script Extender (F4SE) | [42147](https://www.nexusmods.com/fallout4/mods/42147?tab=files) | Main file "Fallout 4 Script Extender" (game 1.11.240) | 0.7.9 | `f4se_loader.exe`, `f4se_1_11_240.dll` → Game. Archive's `Data\Scripts\` → `Data\Scripts\`. Skip `src\`, and skip the archive's `CustomControlMap.txt` (the readme doesn't ask for it) |
| 2 | Address Library for F4SE Plugins | [47327](https://www.nexusmods.com/fallout4/mods/47327?tab=files) | Main file "Address Library - All In One" | 1.11.240 | `F4SE\Plugins\*.bin` → `Data\F4SE\Plugins\` (must include `version-1-11-240-0.bin`) |
| 3 | F4Multiplayer – Co-op over Steam | [109812](https://www.nexusmods.com/fallout4/mods/109812?tab=files) | Main file "F4Multiplayer x.y.z" (newest) (also on [GitHub releases](https://github.com/Jolley71717/F4Multiplayer/releases) as `F4Multiplayer-<version>-nexus.zip`, same contents) | 0.29.0 | Whole zip → Data (`F4SE\`, `Interface\`, and the `F4Multiplayer\` docs folder with `INSTALL.md`) |
| 4 | Unofficial Fallout 4 Patch (UFO4P) | [4598](https://www.nexusmods.com/fallout4/mods/4598?tab=files) | Main file "Unofficial Fallout 4 Patch" | 2.2.2a | `unofficial fallout 4 patch.esp`, both `.ba2`, `.modgroups` → Data. Skip `Docs\`. Needs game 1.11.221+ and **all 15** official DLC/CC items. Skip the optional "Creations Bundle Patches" unless you own the paid Creations Bundle |
| 5 | Addictol (engine fixes; replaces Buffout 4 / X-Cell / Mentats) | [84214](https://www.nexusmods.com/fallout4/mods/84214?tab=files) | Main file "Addictol x.y.z" (newest) | 1.8.0 | `f4se\plugins\*` → `Data\F4SE\Plugins\`; `scripts\*` → `Data\Scripts\`. Skip `build-info.txt`. Needs Microsoft Visual C++ 2015–2022 x64 runtime |
| 6 | Addictol Crash Logger | [84214](https://www.nexusmods.com/fallout4/mods/84214?tab=files) | Main file "Addictol Crash Logger" | 1.8.0 | `F4SE\Plugins\*` → `Data\F4SE\Plugins\`; plus `PDBs\1.11.240.0\Fallout4.pdb` → `Data\F4SE\Plugins\Fallout4.pdb` (that's what its FOMOD does for "AE 1.11.240.0") |
| 7 | High FPS Physics Fix | [44798](https://www.nexusmods.com/fallout4/mods/44798?tab=files) | Main file "High FPS Physics Fix" (game 1.10.130–1.11.240) | 0.8.23 | `F4SE\Plugins\HighFPSPhysicsFix.dll` + `.ini` → `Data\F4SE\Plugins\` |
| 8 | Mod Configuration Menu (MCM) | [21497](https://www.nexusmods.com/fallout4/mods/21497?tab=files) | Main file "Mod Configuration Menu 1.11.240" (**not** 1.40 BETA = NG, **not** 1.39 = OG) | 1.11.240 | Archive's `Data\*` → Data |

**Always install the latest version of each mod**, not the one in the table: the table only records what was
installed on the original PC. The whole group updates together: **everyone in a session needs the same
F4Multiplayer version**, and should have the same content mods (plugins). Before installing a newer file, still
check on its Nexus page that it supports the game version in use (see the
[rules for the agent](../AGENTS.md#rules-for-the-agent)). The [launcher](launcher.md) shows what's missing
or out of date and installs it.

**Don't install Buffout 4 or "Buffout 4 NG"** (Nexus 47359 / 64880): its page says it doesn't support the
Anniversary Edition (1.11.x) and points to Addictol instead. Addictol's page lists Buffout 4, X-Cell, Mentats
and several small fix mods as "do not use alongside"; check that list before adding other engine-fix mods.

## Game settings

1. **Plugin list.** `%LOCALAPPDATA%\Fallout4\Plugins.txt` must contain the UFO4P line with a `*` (= enabled).
   Official DLC and the free Creation Club items load automatically and are not listed:

   ```
   # This file is used by Fallout 4 to keep track of your downloaded content.
   # Please do not modify this file.
   *unofficial fallout 4 patch.esp
   ```

2. **Plugin loading.** In `Documents\My Games\Fallout4\Fallout4Prefs.ini`, under `[Launcher]`, add
   `bEnableFileSelection=1`.

3. **Loose files override archives.** In `Documents\My Games\Fallout4\Fallout4Custom.ini`, add:

   ```ini
   [Archive]
   bInvalidateOlderFiles=1
   sResourceDataDirsFinal=
   ```

   The INI files and `Plugins.txt` are created on the first launch. Start the game once from Steam (to the main
   menu, then quit) before editing them. Back them up first.

4. **Borderless windowed, not exclusive fullscreen.** In `Fallout4Prefs.ini` set `bFull Screen=0` and
   `bBorderless=1` (keep `iSize W/H` at the monitor's resolution). With exclusive fullscreen (`bFull Screen=1`)
   this mod set hung on a black screen at startup on the original PC: every plugin loaded, then the main
   thread sat waiting at 0% CPU and F4Multiplayer wrote a hang report. Switching to borderless windowed fixed it
   (verified). High FPS Physics Fix and Addictol both hook the graphics swap chain, which is the likely reason.

5. **F4Multiplayer's own settings** are in `Data\F4SE\Plugins\F4Multiplayer.ini`. The mod writes this file on its
   first launch, so it isn't in the zip. Most settings are also in the in-game **F1** menu. Only the host hosts:
   F1 → *Host a session* (or `bHost = true`). See `Data\F4Multiplayer\INSTALL.md` for everything else.

## Steps

### 1. Get a clean 1.11.240 game

- Check the version: `Fallout4.exe` → Properties → Details → File version must be `1.11.240.0`. Steam's
  `steamapps\appmanifest_377160.acf` should show `buildid` equal to `TargetBuildID` and `StateFlags` `4`
  (fully installed). If an update is stuck or paused, resume it in Steam's Downloads page first.
- **If the game was downgraded or modded before** (for example for Fallout: London, which needs 1.10.163), the
  folder will have leftovers that Steam's file verification does **not** remove, because it only repairs files
  that belong to the game. Back up anything wanted, then remove them:
  - In the game folder: old `f4se_*` files (e.g. `f4se_1_10_163.dll`), `WinHTTP.dll`, `xSE PluginPreloader.*`,
    `goglog.ini`, `installer.exe-LICENCE.txt`, shortcuts, a `SteamFiles\` folder (downgrader's SteamCMD), a `src\` folder.
  - In Data: any `.esp/.esm/.esl` and `.ba2` that isn't official (official ones: `Fallout4*`, `DLC*`, `cc*`),
    `Data\F4SE\` (old plugins, e.g. a `version-1-10-163-0.bin`), loose `Data\Scripts\` (can replace the game's own
    scripts, e.g. London's `mq101questscript.pex`), `Data\Textures\`, mod settings folders (`PRKF\`, `XDI\`,
    `FO4Edit Cache\`), and videos in `Data\Video\` that aren't the game's (London's were `Ending_*.bk2` and
    `TrainIntro.bk2`; the game's own include `Endgame_*.bk2`).
  - Rename `Documents\My Games\Fallout4` (old INIs and saves) and delete `%LOCALAPPDATA%\Fallout4\Plugins.txt`
    so the game starts fresh. If the old setup has its own uninstaller (Fallout: London's GOG installer registers
    one), run it instead of deleting its folder by hand.
- Then in Steam: Fallout 4 → Properties → Installed Files → **Verify integrity of game files**.
- Start the game once from Steam to the main menu, then quit. This writes fresh INIs.

### 2. Install the mods

Download and install the [mod list](#mod-list), in order. Then apply the [game settings](#game-settings).

The [launcher](launcher.md) can do most of this: `python f4m.py` lists each mod as missing, takes F4Multiplayer
and Addictol from GitHub, picks the others up from the Downloads folder once you've downloaded them from Nexus,
puts the files in the places the table gives, and has a fix button for each game setting. Installing by hand
with the table works the same.

### 3. Verify

- `Game\f4se_loader.exe` and `Game\f4se_1_11_240.dll` are in place, and `Data\F4SE\Plugins\` holds
  `F4Multiplayer.dll`, `version-1-11-240-0.bin`, `Addictol.dll`, `AddictolCrashLogger.dll`, `Fallout4.pdb`,
  `HighFPSPhysicsFix.dll` and `mcm.dll`.
- `python f4m.py --check` ([launcher.md](launcher.md)) reports every mod "up to date" and every game check "ok".
- The user starts the game with `f4se_loader.exe` and reaches the main menu. Then check
  `Documents\My Games\Fallout4\F4SE\`:
  - `f4se.log`: every plugin above listed as loaded, none refused.
  - `F4Multiplayer.log`: its first lines name the game version (1.11.240), the F4SE version, the Address Library
    file and whether Steam is running.
- In game: **F1** opens the F4Multiplayer menu; MCM appears under the pause menu's *Mod Config*.

## Optional: make Steam's Play button start F4SE

Rename `Game\Fallout4Launcher.exe` to `Fallout4Launcher.original.exe` and put a copy of `f4se_loader.exe` in its
place, named `Fallout4Launcher.exe`. Steam's Play button, and a game that a friend's Steam invite starts, then
both run with F4SE (verified: `F4Multiplayer.log` shows "Steam's overlay is in the game"). Side effects: the
vanilla launcher and its Options window are gone (which also stops it rewriting `Fallout4Prefs.ini`), and
**every Steam update or file verification puts the original launcher back**, so redo the swap after those.
To undo: delete the copy and rename the original back. The [launcher](launcher.md) notices a swap that Steam
undid and redoes it with one button.

## Optional: graphics (per player, doesn't affect multiplayer)

The game auto-detects a preset on first launch, often *High*, which swaps objects to blurry low-detail models at
~30–50 m (billboards and signs look smeared). For a strong PC, copy the values from `Game\Ultra.ini` into
`Fallout4Prefs.ini` (same sections and keys): above all `fMeshLODLevel1FadeDist` / `fMeshLODLevel2FadeDist` =
`9999999`, `fLODFadeOutMultObjects=30`, `Items=10`, `Actors=15`, the `[TerrainManager]` distances,
`iShadowMapResolution=4096` and the shadow distances. The original PC kept `iVolumetricLightingQuality=2`
(godrays on High, since Ultra costs a lot of FPS). Back up first. Opening the Fallout 4 Launcher's Options can
rewrite `Fallout4Prefs.ini`.

## Undo

To go back to vanilla: delete the files listed in the [mod list](#mod-list) from the game folder and Data, remove
the UFO4P line from `Plugins.txt`, then verify the game files in Steam. On the original PC the edited INIs and
`Plugins.txt` were backed up as `*.pre-mods.bak` beside them.
