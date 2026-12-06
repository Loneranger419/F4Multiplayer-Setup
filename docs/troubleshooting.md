# Troubleshooting

Part of [F4Multiplayer-Setup](../AGENTS.md). Logs are in `Documents\My Games\Fallout4\F4SE\`.

- **Black screen, nothing ever shows (hang at startup):** set borderless windowed
  ([game settings](setup.md#game-settings) step 4). To confirm it's this, look in
  `Documents\My Games\Fallout4\F4SE\`: `f4se.log` shows every plugin "loaded correctly", `F4Multiplayer.log`
  reaches "Game data ready", then an `F4Multiplayer-hang-*.txt` appears, and `HighFPSPhysicsFix.log` shows
  `Requesting mode ... Windowed: 0`.
- **A new character can't get out of Vault 111 (the exit elevator doesn't trigger):** seen once in a session:
  the elevator's trigger didn't fire for the joining player. Pressing **F7** (teleport to a friend) to the host,
  who was outside, got the elevator sequence going. Afterwards, check in the Pip-Boy that the opening quest
  moved on past leaving the vault. Playing the vault exit offline (not joined), saving outside and then
  rejoining also avoids it.
- **Crash to desktop while saving (autosave/quicksave) in a session (seen with F4Multiplayer 0.27.0):** a known mod bug,
  [issue #756](https://github.com/Jolley71717/F4Multiplayer/issues/756). The crash log shows
  `TESObjectREFR::GetWorldSpace` under `BGSSaveLoadInitialData::SaveInitialData` with F4Multiplayer.dll frames.
  The half-written save is left as `*.fos.tmp`, and earlier saves are fine. 0.28.0 fixed "one possible cause of a
  crash when saving", but the issue was still open in December 2026: fewer autosaves means fewer chances.
  The host here also crashed after saves on 0.29.0 (fast-travel autosave, or loading a save made after one):
  0.29.2 fixed "a crash after a save in a session", which matches that. The fix only helps players who updated.
- **A plugin missing from `f4se.log` or refused there:** wrong version for 1.11.240; get the 1.11.240 build.
- **Crashes:** Addictol Crash Logger writes `crash-<date>.log` in `Documents\My Games\Fallout4\F4SE\`.
  F4Multiplayer's own bug report (F1 → *About* → *Write a bug report*) includes it.
