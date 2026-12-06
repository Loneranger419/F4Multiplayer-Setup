# Pip-Boy companion app with F4Multiplayer

Notes from December 2026: is there a Pip-Boy app (phone or second screen) that works with F4Multiplayer?

## Short answer

No app built for F4Multiplayer is known. The only real option is Bethesda's own **Fallout Pip-Boy** app,
and nobody has tested it with F4Multiplayer.

## What was checked

- F4Multiplayer 0.27.0's guide (`Data\F4Multiplayer\INSTALL.md`) doesn't mention the companion app at all. It
  only covers the in-game Pip-Boy: friends show on its world map, and opening it still pauses your own game.
- The official app (iOS/Android, released November 2015) connects to the game over the home network. In the game
  it's turned on under **Settings → Gameplay → Pip-Boy App**. It shows stats, inventory, map and radio, and can
  swap gear, use items (stimpaks etc.) and fast travel. It talks to the game directly, so F4SE and mods don't change
  how it connects.
- **Getting it is the problem.** A Nexus guide (mod 67428) says it's no longer on Google Play, and the iOS App Store
  link returned "not found" when checked. That suggests it's gone from iOS too, but this wasn't confirmed.
  - If you already own it, you can probably still reinstall it from your purchase history on iOS or your library
    on Google Play.
  - Otherwise people run the old Android APK in an emulator (BlueStacks) on a PC.
- [NimVek/pipboy](https://github.com/NimVek/pipboy) is an open-source Python tool for the app's network protocol
  (emulate the app, act as a server, or sit in the middle as a proxy). It's a developer tool, not something you'd
  use as a Pip-Boy screen.

## Not verified (guesses)

- Whether the app still works on game version 1.11.240. No reports either way were found.
- How it behaves in a co-op session. Each player would connect their own phone to their own PC, which should be
  fine. The risky actions are the ones the app can trigger without opening the in-game menu: fast travel,
  equipping items and using items. F4Multiplayer is an alpha: back up the save before trying those in a session.

## Trying it

Nothing gets installed on the game side: turn on **Settings → Gameplay → Pip-Boy App** in game, then connect from
the app on the same network. Turning the setting off undoes it.

## Sources

- [Nexus Mods guide 67428 (app status, BlueStacks)](https://www.nexusmods.com/fallout4/mods/67428)
- [Fallout Pip-Boy on the App Store](https://apps.apple.com/app/fallout-pip-boy/id1049061806)
- [Pocket Gamer: how to use the Pip-Boy app](https://www.pocketgamer.com/fallout-4/fallout-4-how-to-use-the-pip-boy-companion-app-on-ios-and-android)
- [NimVek/pipboy on GitHub](https://github.com/NimVek/pipboy)
