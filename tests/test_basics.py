"""Versions, executables, Steam lookup, settings."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import FakeGame, make_pe, write

from f4msetup import SETTINGS_SCHEMA, settings as settingsmod, steam, versions


class Versions(unittest.TestCase):
    def test_compare(self):
        for a, b, want in [("0.29.0.0", "0.29.3", -1), ("1.8.0.0", "1.8.0", 0), ("2.2.2", "2.2.2a", -1),
                           ("2.2.2a", "2.2.2a", 0), ("2.2.2b", "2.2.2a", 1), ("0.8.23", "0.8.6", 1),
                           ("0.29.10", "0.29.3", 1), ("v0.29.3", "0.29.3", 0), ("1.11.240", "1.11.300", -1),
                           ("1.40-BETA2", "1.39", 1)]:
            self.assertEqual(versions.compare(a, b), want, f"{a} vs {b}")

    def test_base_and_pretty(self):
        self.assertEqual(versions.base("2.2.2a"), "2.2.2")
        self.assertEqual(versions.pretty("0.29.0.0"), "0.29.0")
        self.assertEqual(versions.pretty("1.11.240"), "1.11.240")
        self.assertEqual(versions.pretty(None), "-")

    def test_reads_executables(self):
        with tempfile.TemporaryDirectory() as t:
            dll = make_pe(Path(t) / "a.dll", (0, 29, 3, 0), timestamp=1788291797)
            self.assertEqual(versions.pe_version_str(str(dll)), "0.29.3.0")
            self.assertEqual(versions.pe_timestamp(str(dll)), 1788291797)
            bare = make_pe(Path(t) / "b.dll", None, timestamp=5)          # no version, implausible date
            self.assertIsNone(versions.pe_version(str(bare)))
            self.assertIsNone(versions.pe_timestamp(str(bare)))
            self.assertIsNone(versions.pe_version(str(Path(t) / "missing.dll")))
            self.assertIsNone(versions.pe_version(str(write(Path(t) / "text.dll", "not an executable"))))


class Steam(unittest.TestCase):
    def test_finds_game_in_second_library(self):
        with tempfile.TemporaryDirectory() as t:
            g = FakeGame(Path(t), modded=False)
            root = Path(t) / "Steam"
            vdf = ('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"apps"\n\t\t{\n\t\t\t"228980"\t\t"1"\n\t\t}\n\t}\n'
                   '\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"apps"\n\t\t{\n\t\t\t"377160"\t\t"38308066801"\n\t\t}\n\t}\n}\n'
                   % (str(root).replace("\\", "\\\\"), str(g.lib).replace("\\", "\\\\")))
            write(root / "steamapps" / "libraryfolders.vdf", vdf)
            self.assertEqual(steam.library_folders(root)[0], g.lib)        # the library that lists the game first
            with mock.patch.object(steam, "steam_roots", return_value=[root]):
                self.assertEqual(steam.find_game(), g.dir)
            st = steam.steam_state(g.dir)
            self.assertTrue(st.found)
            self.assertFalse(st.update_pending)

    def test_update_pending(self):
        with tempfile.TemporaryDirectory() as t:
            g = FakeGame(Path(t), modded=False)
            acf = g.lib / "steamapps" / "appmanifest_377160.acf"
            acf.write_text(acf.read_text().replace('"TargetBuildID"\t\t"100"', '"TargetBuildID"\t\t"101"'))
            self.assertTrue(steam.steam_state(g.dir).update_pending)

    def test_resolve_ignores_case(self):
        with tempfile.TemporaryDirectory() as t:
            write(Path(t) / "Data" / "F4SE" / "Plugins" / "X.dll")
            got = steam.resolve_ci(Path(t), "data/f4se/plugins/x.dll")
            self.assertEqual(got.parent.name, "Plugins")                   # reuses the folder as it is spelled
            self.assertEqual(got.name, "X.dll")
            self.assertEqual(steam.resolve_ci(Path(t), "Data/New/y.dll").name, "y.dll")

    def test_proton_folders(self):
        with tempfile.TemporaryDirectory() as t:
            g = FakeGame(Path(t), modded=False)
            user = g.lib / "steamapps" / "compatdata" / "377160" / "pfx" / "drive_c" / "users" / "steamuser"
            (user / "Documents").mkdir(parents=True)
            with mock.patch.object(steam, "IS_WINDOWS", False):
                d = steam.game_dirs(g.dir)
            self.assertEqual(d.my_games, user / "Documents" / "My Games" / "Fallout4")
            self.assertEqual(d.plugins_txt, user / "AppData" / "Local" / "Fallout4" / "Plugins.txt")


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.patches = [mock.patch.object(settingsmod, "SETTINGS_PATH", t / "local" / "settings.json"),
                        mock.patch.object(settingsmod, "LEGACY_SETTINGS_PATH", t / "settings.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_no_file(self):
        s = settingsmod.load()
        self.assertEqual(s.loaded_schema, 0)
        self.assertEqual(set(s.to_confirm()), {"gameDir", "downloadsDir"})

    def test_round_trip(self):
        s = settingsmod.Settings(game_dir="G", installed={"mcm": {"version": "1.11.240", "size": 5, "mtime": 6}})
        settingsmod.save(s)
        data = json.loads(settingsmod.SETTINGS_PATH.read_text())
        self.assertEqual(data["schemaVersion"], SETTINGS_SCHEMA)
        back = settingsmod.load()
        self.assertEqual((back.game_dir, back.downloads_dir, back.loaded_schema), ("G", None, SETTINGS_SCHEMA))
        self.assertEqual(back.installed["mcm"]["size"], 5)
        self.assertEqual(back.to_confirm(), [])

    def test_migrates_schema_1_from_the_powershell_scripts(self):
        settingsmod.LEGACY_SETTINGS_PATH.write_text(json.dumps({
            "schemaVersion": 1, "writtenBy": "1.0.0", "gameDir": "G",
            "installed": {"Unofficial Fallout 4 Patch": "2.2.2a", "Mod Configuration Menu": "1.11.240"}}))
        s = settingsmod.load()
        self.assertEqual(s.loaded_schema, 1)
        self.assertEqual(s.installed, {"ufo4p": {"version": "2.2.2a"}, "mcm": {"version": "1.11.240"}})
        self.assertEqual(s.to_confirm(), ["downloadsDir"])                 # only what's new since schema 1
        settingsmod.save(s)
        self.assertTrue(settingsmod.SETTINGS_PATH.exists())
        self.assertFalse(settingsmod.LEGACY_SETTINGS_PATH.exists())        # moved into local/
        self.assertEqual(settingsmod.load().loaded_schema, SETTINGS_SCHEMA)

    def test_newer_schema_is_refused(self):
        write(settingsmod.SETTINGS_PATH, json.dumps({"schemaVersion": SETTINGS_SCHEMA + 1, "writtenBy": "9.0.0"}))
        before = settingsmod.SETTINGS_PATH.read_bytes()
        with self.assertRaises(settingsmod.SettingsTooNew):
            settingsmod.load()
        self.assertEqual(settingsmod.SETTINGS_PATH.read_bytes(), before)

    def test_broken_file(self):
        write(settingsmod.SETTINGS_PATH, "{ not json")
        with self.assertRaises(settingsmod.SettingsError):
            settingsmod.load()

    def test_unknown_keys_survive(self):
        write(settingsmod.SETTINGS_PATH, json.dumps({"schemaVersion": SETTINGS_SCHEMA, "gameDir": "G", "later": 1}))
        s = settingsmod.load()
        settingsmod.save(s)
        self.assertEqual(json.loads(settingsmod.SETTINGS_PATH.read_text())["later"], 1)


if __name__ == "__main__":
    unittest.main()
