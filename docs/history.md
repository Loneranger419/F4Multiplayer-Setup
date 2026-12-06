# History of the original setup (December 2026)

Part of [F4Multiplayer-Setup](../AGENTS.md). For context; another PC won't need all of this.

1. The game folder held a Fallout: London install on a downgraded 1.10.163 game, and a Steam update to 1.11.240
   had stalled halfway, so `Fallout4.exe`, `Fallout4.esm` and several base `.ba2` files were missing.
2. London was dropped: its files were deleted, its leftovers in the game folder and Data were removed (list
   under [setup step 1](setup.md#1-get-a-clean-111240-game)), its GOG uninstaller was run, the downgrader
   download, old INI backups and an old Wrye Bash folder were deleted, and `My Games\Fallout4` was set aside.
3. The Steam update was resumed and the files verified, giving a clean 1.11.240.
4. F4SE 0.7.9, Address Library 1.11.240 and F4Multiplayer 0.27.0 were installed and checked by hash.
5. UFO4P, Addictol + Crash Logger, High FPS Physics Fix and MCM were added (after checking each page for
   1.11.240 support: Buffout 4 NG was rejected for not supporting AE), and the
   [game settings](setup.md#game-settings) were applied.
6. The first launch hung on a black screen in exclusive fullscreen. Switching to borderless windowed fixed it,
   and the game reached the main menu with all six F4SE plugins loaded.
7. On 4 December 2026 every mod was checked against its Nexus Files tab. Only F4Multiplayer was behind: it went from
   0.27.0 to 0.29.0 (GitHub release zip, SHA-256 checked against the release), the five changed files were replaced
   and checked by hash, and `F4Multiplayer.ini` was left as it was.
8. On 5 December 2026 the guide and scripts moved out of the game folder into this repo, and the mod list stopped
   pinning versions: always install the newest.
