# Playing together

Part of [F4Multiplayer-Setup](../AGENTS.md).

1. Everyone starts the game with `f4se_loader.exe` and loads a save. If a Steam invite starts the game for you,
   it starts **without** F4SE: close it, start it with the loader, then accept the invite or *Join Game* again.
   (The optional [launcher swap](setup.md#optional-make-steams-play-button-start-f4se) avoids this.)
2. The host turns on F1 → *Host a session*. Hosting starts once the host is in the world (for a new character,
   after leaving Vault 111).
3. The host invites friends via the Steam overlay (Shift+Tab → Friends → right-click → *Invite to Game*), or a
   friend right-clicks the host → *Join Game*.
4. If mods differ, F1 → *Compare mods* shows which. Content from a mod only one player has is left out in the
   other games.

F4Multiplayer is an alpha: back up saves or start a fresh character.

## Mods to hold off on (for now)

- Large script-heavy mods (e.g. Sim Settlements 2): workshop building is only partly shared between players.
- Alternate-start mods (e.g. Start Me Up): untested with F4Multiplayer per its guide.
- LooksMenu with heavily sculpted faces: untested with how friends' faces are shown.
- UI overhauls (FallUI, DEF_UI): may clash with the F1 menu (untested; a precaution, not from the guide).
- Cosmetic-only mods (textures, ENB/ReShade, sounds) may differ per player. The host can list cosmetic plugins
  in `sIgnoredPlugins` so joiners aren't warned about them.
