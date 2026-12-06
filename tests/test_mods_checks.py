"""Telling which version is installed, and the health checks with their fixes."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import MCM_FILES, UFO4P_FILES, FakeGame, make_pe, write

from f4msetup import checks, mods
from f4msetup.settings import Settings
from f4msetup.sources import NexusFile


def nexus(name, rows):
    return [NexusFile(name, v, cat, date, i, None) for i, (v, cat, date) in enumerate(rows)]


UFO4P = nexus("Unofficial Fallout 4 Patch", UFO4P_FILES)
MCM = [NexusFile(f"Mod Configuration Menu {v}", v, cat, date, i, None) for i, (v, cat, date) in enumerate(MCM_FILES)]


class Detect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.g = FakeGame(Path(self.tmp.name))
        self.game = self.g.info

    def tearDown(self):
        self.tmp.cleanup()

    def det(self, mod_id, settings=None, files=None):
        return mods.detect(mods.BY_ID[mod_id], self.game, settings or Settings(), files)

    def test_game_version(self):
        self.assertEqual(self.game.version, "1.11.240")
        self.assertEqual(self.game.version4, "1.11.240.0")

    def test_versions_read_from_files(self):
        self.assertEqual(self.det("f4mp").version, "0.29.0.0")
        self.assertEqual(self.det("f4se").version, "0.7.9")               # stored as 0,0,7,9
        self.assertEqual(self.det("addrlib").version, "1.11.240")
        self.assertEqual(self.det("hfpf").how, "file")

    def test_not_installed(self):
        (self.g.plugins / "Addictol.dll").unlink()
        self.assertFalse(self.det("addictol").present)

    def test_address_library_without_this_game_version(self):
        (self.g.plugins / "version-1-11-240-0.bin").unlink()
        self.assertEqual(self.det("addrlib").version, "1.10.163")

    def test_ufo4p_hotfix_letter_from_build_date(self):
        # The plugin says 2.2.2; it was built after 2.2.2 was uploaded and before 2.2.2a was: it's 2.2.2a.
        d = self.det("ufo4p", files=UFO4P)
        self.assertEqual((d.version, d.how), ("2.2.2a", "date"))
        esp = self.g.data / "unofficial fallout 4 patch.esp"
        os.utime(esp, (1787085000, 1787085000))                           # built before the 2.2.2 upload
        self.assertEqual(self.det("ufo4p", files=UFO4P).version, "2.2.2")

    def test_ufo4p_single_candidate_needs_no_dates(self):
        esp = self.g.data / "unofficial fallout 4 patch.esp"
        os.utime(esp, (1900000000, 1900000000))                           # a date that matches nothing
        self.assertEqual(self.det("ufo4p", files=[f for f in UFO4P if f.version != "2.2.2"]).version, "2.2.2a")

    def test_ufo4p_unknown_offers_choices(self):
        os.utime(self.g.data / "unofficial fallout 4 patch.esp", (1900000000, 1900000000))
        d = self.det("ufo4p", files=UFO4P)
        self.assertTrue(d.present)
        self.assertIsNone(d.version)
        self.assertEqual(d.candidates, ["2.2.2a", "2.2.2"])               # 2.2.1a doesn't match the plugin

    def test_mcm_from_dll_build_time(self):
        d = self.det("mcm", files=MCM)
        self.assertEqual((d.version, d.how), ("1.11.240", "date"))
        self.assertIsNone(self.det("mcm").version)                        # offline, nothing recorded

    def test_recorded_version_and_its_fingerprint(self):
        s = Settings()
        mod = mods.BY_ID["mcm"]
        mods.record_version(s, mod, self.game, "1.11.240")
        d = self.det("mcm", s)                                            # offline: the record is all there is
        self.assertEqual((d.version, d.how), ("1.11.240", "recorded"))
        make_pe(self.g.plugins / "mcm.dll", None, timestamp=1780909000, extra=b"changed")   # replaced by hand
        self.assertEqual(self.det("mcm", s, MCM).version, "1.11.221")     # the file wins over the stale record

    def test_stale_ufo4p_record_is_dropped(self):
        s = Settings(installed={"ufo4p": {"version": "2.2.1a"}})          # plugin now says 2.2.2
        self.assertEqual(self.det("ufo4p", s, UFO4P).version, "2.2.2a")

    def test_latest_file_ignores_other_files_of_the_page(self):
        files = [NexusFile("Addictol Crash Logger", "1.8.0", "MAIN", 20, 1, None),
                 NexusFile("Addictol 1.8.0", "1.8.0", "MAIN", 10, 2, None),
                 NexusFile("Addictol 1.7.1", "1.7.1", "OLD_VERSION", 5, 3, None)]
        self.assertEqual(mods.latest_file(mods.BY_ID["addictol"], files).file_id, 2)
        self.assertEqual(mods.latest_file(mods.BY_ID["crashlogger"], files).file_id, 1)


class Ini(unittest.TestCase):
    def test_get_and_set_keep_the_file_as_it_was(self):
        with tempfile.TemporaryDirectory() as t:
            p = write(Path(t) / "a.ini", "[Display]\r\nbFull Screen=1\r\niSize W=2560\r\n\r\n[Launcher]\r\nx=1\r\n")
            self.assertEqual(checks.ini_get(p, "display", "bfull screen"), "1")
            self.assertIsNone(checks.ini_get(p, "Display", "bBorderless"))
            checks.ini_set(p, "Display", {"bFull Screen": "0", "bBorderless": "1"})
            checks.ini_set(p, "Archive", {"bInvalidateOlderFiles": "1"})
            raw = p.read_bytes()
            self.assertNotIn(b"\n\n", raw.replace(b"\r\n", b""))           # still CRLF throughout
            text = raw.decode()
            self.assertEqual(text, "[Display]\r\nbFull Screen=0\r\niSize W=2560\r\nbBorderless=1\r\n\r\n"
                                   "[Launcher]\r\nx=1\r\n\r\n[Archive]\r\nbInvalidateOlderFiles=1\r\n")

    def test_set_creates_file(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "new.ini"
            checks.ini_set(p, "Archive", {"a": "1", "b": ""})
            self.assertEqual(checks.ini_get(p, "Archive", "a"), "1")
            self.assertEqual(checks.ini_get(p, "Archive", "b"), "")


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.g = FakeGame(Path(self.tmp.name))
        self.backups = Path(self.tmp.name) / "backups"

    def tearDown(self):
        self.tmp.cleanup()

    def states(self):
        return {c.id: c for c in checks.run_checks(self.g.info, self.g.dirs)}

    def test_healthy_setup(self):
        st = self.states()
        bad = {k: v.title for k, v in st.items() if v.state in ("bad", "warn")}
        self.assertEqual(bad, {})
        self.assertEqual(st["swap"].state, "info")                         # optional on Windows, offered
        self.assertFalse(any(c.blocks_play for c in st.values()))

    def test_game_update_breaks_f4se_and_address_library(self):
        make_pe(self.g.dir / "Fallout4.exe", (1, 11, 300, 0))
        st = self.states()
        self.assertEqual((st["f4se"].state, st["addrlib"].state), ("bad", "bad"))
        self.assertTrue(st["f4se"].blocks_play)

    def test_swap_life_cycle(self):
        game = self.g.dir
        self.assertEqual(checks.swap_state(game), "off")
        checks.do_swap(game)
        self.assertEqual(checks.swap_state(game), "active")
        self.assertTrue((game / "Fallout4Launcher.original.exe").read_bytes().startswith(b"vanilla"))
        self.assertEqual(self.states()["swap"].state, "ok")

        make_pe(game / "f4se_loader.exe", (0, 0, 7, 10), extra=b"f4se_loader new")      # F4SE updated
        self.assertEqual(checks.swap_state(game), "stale")
        checks.do_swap(game)
        self.assertEqual(checks.swap_state(game), "active")
        self.assertTrue((game / "Fallout4Launcher.original.exe").read_bytes().startswith(b"vanilla"))

        write(game / "Fallout4Launcher.exe", b"vanilla launcher v2 " * 200000)          # Steam restored it
        self.assertEqual(checks.swap_state(game), "undone")
        self.assertEqual(self.states()["swap"].fix_label, "Redo swap")
        checks.do_swap(game)
        self.assertEqual(checks.swap_state(game), "active")
        self.assertTrue((game / "Fallout4Launcher.original.exe").read_bytes().startswith(b"vanilla launcher v2"))

        checks.undo_swap(game)
        self.assertEqual(checks.swap_state(game), "off")
        self.assertTrue((game / "Fallout4Launcher.exe").read_bytes().startswith(b"vanilla launcher v2"))

    def test_swap_is_required_on_linux(self):
        with mock.patch.object(checks, "IS_WINDOWS", False):
            c = self.states()["swap"]
        self.assertEqual(c.state, "bad")
        self.assertTrue(c.blocks_play)

    def test_fixes(self):
        d = self.g.dirs
        write(d.prefs_ini, "[Display]\r\nbBorderless=0\r\nbFull Screen=1\r\n")
        write(d.custom_ini, "[Display]\r\niLocation X=0\r\n")
        write(d.plugins_txt, "# comment\r\nunofficial fallout 4 patch.esp\r\n")          # listed but not enabled
        st = self.states()
        self.assertEqual({k: st[k].state for k in ("display", "archive", "plugins", "fileselection")},
                         {"display": "bad", "archive": "warn", "plugins": "bad", "fileselection": "bad"})
        for c in ("display", "archive", "plugins", "fileselection"):
            checks.apply_fix(st[c].fix, self.g.info, d, self.backups)
        st = self.states()
        self.assertTrue(all(st[k].state == "ok" for k in ("display", "archive", "plugins", "fileselection")))
        self.assertEqual(d.plugins_txt.read_text().count("unofficial fallout 4 patch.esp"), 1)
        self.assertIn("iLocation X=0", d.custom_ini.read_text())                         # other settings untouched
        saved = sorted(p.name.split("_", 2)[2] for p in (self.backups / "config").iterdir())
        self.assertEqual(saved, ["Fallout4Custom.ini", "Fallout4Prefs.ini", "Fallout4Prefs.ini", "Plugins.txt"])

    def test_missing_dlc_and_fresh_game(self):
        (self.g.data / "DLCCoast.esm").unlink()
        self.g.dirs.prefs_ini.unlink()
        st = self.states()
        self.assertEqual(st["dlc"].state, "warn")
        self.assertIn("DLCCoast", st["dlc"].detail)
        self.assertEqual(st["inis"].state, "warn")

    def test_crash_log_is_reported(self):
        write(self.g.dirs.f4se_logs / "crash-2026-12-04-17-23-52.log", "x")
        self.assertEqual(self.states()["crash"].state, "warn")             # written just now: recent


if __name__ == "__main__":
    unittest.main()
