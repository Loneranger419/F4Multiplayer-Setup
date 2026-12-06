"""Installing archives into a throwaway game folder, and the whole flow through core."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import MCM_FILES, UFO4P_FILES, FakeGame, make_zip, pe_bytes

from f4msetup import checks, core, installer, mods, settings as settingsmod
from f4msetup.sources import GithubAsset, GithubRelease, NexusFile, sha256_of


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.g = FakeGame(self.t)
        self.game = self.g.info
        self.backups = self.t / "backups"
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def unpack(self, files: dict, name="mod.zip") -> Path:
        self.n += 1
        return installer.extract(make_zip(self.t / f"dl{self.n}" / name, files), self.t / f"work{self.n}")

    def plan(self, mod_id, files, **kw):
        return installer.make_plan(mods.BY_ID[mod_id], self.unpack(files), self.game, **kw)

    def f4mp_zip(self, version=(0, 29, 3, 0)):
        return {"F4SE/Plugins/F4Multiplayer.dll": pe_bytes(self.t, version),
                "F4SE/Plugins/F4Multiplayer/lang/en.txt": "hello",
                "Interface/F4Multiplayer/MPMenu.swf": "swf",
                "F4Multiplayer/INSTALL.md": "guide"}


class Plans(Base):
    def test_f4multiplayer(self):
        p = self.plan("f4mp", self.f4mp_zip())
        self.assertEqual({i.dest_rel: i.action for i in p.items}, {
            "Data/F4SE/Plugins/F4Multiplayer.dll": "replace", "Data/F4SE/Plugins/F4Multiplayer/lang/en.txt": "add",
            "Data/Interface/F4Multiplayer/MPMenu.swf": "add", "Data/F4Multiplayer/INSTALL.md": "add"})
        self.assertEqual(p.summary(), "1 replaced, 3 added")

    def test_f4se_in_a_wrapper_folder(self):
        top = "f4se_0_07_10/"
        p = self.plan("f4se", {top + "f4se_loader.exe": pe_bytes(self.t, (0, 0, 7, 10), extra=b"f4se"),
                               top + "f4se_1_11_240.dll": pe_bytes(self.t, (0, 0, 7, 10)),
                               top + "Data/Scripts/F4SE.pex": "pex", top + "Data/Scripts/Source/User/F4SE.psc": "psc",
                               top + "src/f4se/main.cpp": "code", top + "f4se_readme.txt": "read",
                               top + "CustomControlMap.txt": "map"})
        dests = sorted(i.dest_rel for i in p.items)
        self.assertEqual(dests, ["Data/Scripts/F4SE.pex", "Data/Scripts/Source/User/F4SE.psc",
                                 "f4se_1_11_240.dll", "f4se_loader.exe"])
        self.assertEqual(len(p.ignored), 3)                                # src, readme, control map

    def test_addictol_keeps_the_users_settings(self):
        p = self.plan("addictol", {"f4se/plugins/Addictol.dll": pe_bytes(self.t, (1, 9, 0, 0)),
                                   "f4se/plugins/Addictol.toml": "defaults = 1\n",
                                   "f4se/plugins/Addictol_SNCT.ini": "", "scripts/Addictol.pex": "pex",
                                   "build-info.txt": "x"})
        acts = {i.dest.name: i.action for i in p.items}
        self.assertEqual(acts, {"Addictol.dll": "replace", "Addictol.toml": "keep", "Addictol_SNCT.ini": "add",
                                "Addictol.pex": "add"})
        # lower-case 'f4se/plugins' lands in the existing 'F4SE/Plugins'
        self.assertTrue(all("f4se/plugins" not in i.dest_rel for i in p.items))

    def test_crash_logger_takes_the_pdb_for_this_game_version(self):
        files = {"F4SE/Plugins/AddictolCrashLogger.dll": pe_bytes(self.t, (1, 9, 0, 0)),
                 "F4SE/Plugins/AddictolCrashLogger.toml": "t",
                 "PDBs/1.11.240.0/Fallout4.pdb": "new pdb", "PDBs/1.10.163.0/Fallout4.pdb": "old game",
                 "fomod/ModuleConfig.xml": "<x/>"}
        p = self.plan("crashlogger", files)
        pdb = next(i for i in p.items if i.dest.name == "Fallout4.pdb")
        self.assertEqual(pdb.rel, "PDBs/1.11.240.0/Fallout4.pdb")
        self.assertEqual(pdb.dest_rel, "Data/F4SE/Plugins/Fallout4.pdb")
        del files["PDBs/1.11.240.0/Fallout4.pdb"]                          # an archive without this game's PDB
        with self.assertRaises(installer.InstallError):
            self.plan("crashlogger", files)

    def test_mcm_and_ufo4p_layouts(self):
        p = self.plan("mcm", {"Data/F4SE/Plugins/mcm.dll": pe_bytes(self.t), "Data/Interface/MCM.swf": "s",
                              "Data/MCM/Settings/readme.txt": "r", "Data/Scripts/MCM.pex": "p"})
        self.assertEqual(len(p.items), 4)
        p = self.plan("ufo4p", {"unofficial fallout 4 patch.esp": "esp v2", "unofficial fallout 4 patch - main.ba2": "b",
                                "unofficial fallout 4 patch - textures.ba2": "b", "unofficial fallout 4 patch.modgroups": "m",
                                "Docs/UFO4P Readme.txt": "docs"})
        self.assertEqual(sorted(i.dest_rel for i in p.items)[0], "Data/unofficial fallout 4 patch - main.ba2")
        self.assertEqual(p.count("replace"), 1)

    def test_unknown_files_stop_the_install(self):
        files = self.f4mp_zip()
        files["Tools/extra.exe"] = "who knows"
        with self.assertRaises(installer.InstallError) as e:
            self.plan("f4mp", files)
        self.assertIn("Tools/extra.exe", str(e.exception))

    def test_the_wrong_mod_is_refused(self):
        with self.assertRaises(installer.InstallError):
            self.plan("addictol", self.f4mp_zip())
        with self.assertRaises(installer.InstallError):
            self.plan("f4mp", {"readme.txt": "nothing else"})

    def test_identical_files_are_left_alone(self):
        files = self.f4mp_zip()
        files["F4SE/Plugins/F4Multiplayer.dll"] = (self.g.plugins / "F4Multiplayer.dll").read_bytes()
        self.assertEqual(self.plan("f4mp", files).count("same"), 1)

    def test_unsafe_zip_paths_are_refused(self):
        z = make_zip(self.t / "evil.zip", {"../outside.txt": "x"})
        with self.assertRaises(installer.InstallError):
            installer.extract(z, self.t / "evil-work")
        self.assertFalse((self.t / "outside.txt").exists())


class Apply(Base):
    def test_install_backup_and_undo(self):
        dll = self.g.plugins / "F4Multiplayer.dll"
        before = sha256_of(dll)
        p = self.plan("f4mp", self.f4mp_zip(), version="0.29.3", from_version="0.29.0.0")
        backup = installer.apply_plan(p, self.backups)
        self.assertEqual(mods.detect(mods.BY_ID["f4mp"], self.game, settingsmod.Settings()).version, "0.29.3.0")
        self.assertEqual((self.g.plugins / "F4Multiplayer.ini").read_text(), "bHost = true\n")
        self.assertEqual(sha256_of(backup / "files" / "Data/F4SE/Plugins/F4Multiplayer.dll"), before)
        self.assertFalse(list(self.g.dir.rglob("*.f4m-new")))

        listed = installer.list_backups(self.backups)
        self.assertEqual((listed[0]["mod"], listed[0]["from"], listed[0]["to"]), ("f4mp", "0.29.0.0", "0.29.3"))
        installer.restore(listed[0], self.g.dir)
        self.assertEqual(sha256_of(dll), before)
        self.assertFalse((self.g.data / "F4Multiplayer" / "INSTALL.md").exists())       # added files removed
        self.assertEqual(installer.list_backups(self.backups), [])

    def test_failure_puts_everything_back(self):
        dll = self.g.plugins / "F4Multiplayer.dll"
        before = sha256_of(dll)
        p = self.plan("f4mp", self.f4mp_zip())
        real_replace, calls = os.replace, []

        def flaky(src, dst):
            calls.append(dst)
            if len(calls) == 3:
                raise PermissionError("file in use")
            return real_replace(src, dst)
        with mock.patch.object(installer.os, "replace", flaky):
            with self.assertRaises(installer.InstallError) as e:
                installer.apply_plan(p, self.backups)
        self.assertIn("undone", str(e.exception))
        self.assertEqual(sha256_of(dll), before)
        self.assertFalse((self.g.data / "Interface" / "F4Multiplayer" / "MPMenu.swf").exists())
        self.assertFalse(list(self.g.dir.rglob("*.f4m-new")))
        self.assertEqual(installer.list_backups(self.backups), [])

    def test_only_the_newest_backups_are_kept(self):
        for i in range(installer.KEEP_BACKUPS + 2):
            p = self.plan("f4mp", self.f4mp_zip((0, 30, i, 0)), version=f"0.30.{i}")
            with mock.patch.object(installer, "_stamp", return_value=f"2026-12-06_00000{i}"):
                installer.apply_plan(p, self.backups)
        kept = installer.list_backups(self.backups)
        self.assertEqual(len(kept), installer.KEEP_BACKUPS)
        self.assertEqual(kept[0]["to"], f"0.30.{installer.KEEP_BACKUPS + 1}")

    @unittest.skipUnless(installer._tools(), "no 7z-capable tool on this machine")
    def test_7z_archives(self):
        src = self.t / "src7z"
        for name, content in self.f4mp_zip().items():
            (src / name).parent.mkdir(parents=True, exist_ok=True)
            (src / name).write_bytes(content if isinstance(content, bytes) else content.encode())
        archive = self.t / "mod.7z"
        exe, kind = installer._tools()[0]
        cmd = [exe, "-a", "-cf", str(archive), "-C", str(src), "."] if kind == "tar" else [exe, "a", str(archive), str(src / "*")]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest(f"couldn't build a .7z here: {r.stderr[:100]}")
        root = installer.extract(archive, self.t / "work7z")
        p = installer.make_plan(mods.BY_ID["f4mp"], root, self.game)
        self.assertEqual(p.changes, 4)


class Downloads(Base):
    def test_finds_only_the_finished_right_file(self):
        d = self.t / "Downloads"
        d.mkdir()
        f = NexusFile("Addictol 1.9.0", "1.9.0", "MAIN", 1790000000, 1, 10)
        addictol, logger = mods.BY_ID["addictol"], mods.BY_ID["crashlogger"]
        self.assertIsNone(installer.find_download(addictol, f, d))
        (d / "Addictol Crash Logger-84214-1-9-0-1790000555.zip").write_bytes(b"0123456789")   # other file, same page
        (d / "Addictol 1.9.0-84214-1-9-0-1790000000.zip.crdownload").write_bytes(b"0123456789")
        (d / "Addictol 1.8.0-84214-1-8-0-1780000000.zip").write_bytes(b"0123456789")          # older version
        self.assertIsNone(installer.find_download(addictol, f, d))
        target = d / "Addictol 1.9.0-84214-1-9-0-1790000000.zip"
        target.write_bytes(b"0123")                                                           # still downloading
        self.assertIsNone(installer.find_download(addictol, f, d))
        target.write_bytes(b"0123456789")
        self.assertEqual(installer.find_download(addictol, f, d), target)
        other = NexusFile("Addictol Crash Logger", "1.9.0", "MAIN", 1790000777, 2, 10)
        self.assertIsNone(installer.find_download(logger, other, d))                          # not this upload
        dup = d / "Addictol 1.9.0-84214-1-9-0-1790000000 (1).zip"
        dup.write_bytes(b"0123456789")
        os.utime(dup, (time.time() + 5, time.time() + 5))
        self.assertEqual(installer.find_download(addictol, f, d), dup)                        # newest copy


class Flow(Base):
    """core.build_status and core.install, with the network replaced by fixed answers."""

    def setUp(self):
        super().setUp()
        self.settings = settingsmod.Settings(game_dir=str(self.g.dir), downloads_dir=str(self.t / "Downloads"))
        (self.t / "Downloads").mkdir()
        self.patches = [mock.patch.object(core, "BACKUPS_DIR", self.backups),
                        mock.patch.object(core, "TMP_DIR", self.t / "tmp"),
                        mock.patch.object(core, "DOWNLOADS_CACHE", self.t / "cache"),
                        mock.patch.object(core, "LOG_FILE", self.t / "launcher.log"),
                        mock.patch.object(core.steam, "game_dirs", return_value=self.g.dirs),
                        mock.patch.object(core.gamemod, "is_running", return_value=False)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        super().tearDown()

    def remote(self, f4mp="0.29.3", hfpf="0.8.23"):
        def nf(name, version, date=1790000000, size=None):
            return NexusFile(name, version, "MAIN", date, 1, size)
        nexus = {42147: [nf("Fallout 4 Script Extender", "0.7.9")], 47327: [nf("Address Library - All In One", "1.11.240")],
                 109812: [nf(f"F4Multiplayer {f4mp}", f4mp)],
                 4598: [NexusFile("Unofficial Fallout 4 Patch", v, c, d, 1, None) for v, c, d in UFO4P_FILES],
                 84214: [nf("Addictol 1.8.0", "1.8.0"), nf("Addictol Crash Logger", "1.8.0")],
                 44798: [nf("High FPS Physics Fix", hfpf, 1790000123, 0)],
                 21497: [NexusFile(f"Mod Configuration Menu {v}", v, c, d, 1, None) for v, c, d in MCM_FILES]}
        rel = GithubRelease("Jolley71717/F4Multiplayer", f"v{f4mp}", f4mp, "Fixes\n- things", "page", "2026-12-05",
                            (GithubAsset(f"F4Multiplayer-{f4mp}.zip", "https://github.com/x/dev.zip", 1, None),
                             GithubAsset(f"F4Multiplayer-{f4mp}-nexus.zip", "https://github.com/x/nexus.zip", 1, None)))
        return core.Remote(nexus=nexus, releases={rel.repo: rel}, at=time.time())

    def test_status_offline_then_online(self):
        st = core.build_status(self.settings)
        self.assertEqual(st.by_id("f4mp").state, "unchecked")
        self.assertEqual(st.by_id("mcm").state, "unchecked")               # unknown, but nothing to ask about yet
        st = core.build_status(self.settings, self.remote())
        states = {m.mod.id: m.state for m in st.mods}
        self.assertEqual(states.pop("f4mp"), "update")
        self.assertEqual(set(states.values()), {"ok"})
        f4mp = st.by_id("f4mp")
        self.assertTrue(f4mp.asset.name.endswith("-nexus.zip"))            # the right release file
        self.assertTrue(f4mp.can_install)
        self.assertTrue(st.settings_changed)                               # date-matched versions get remembered
        self.assertEqual(self.settings.installed["ufo4p"]["version"], "2.2.2a")
        again = core.build_status(self.settings)                           # ...so they're known offline too
        self.assertEqual(again.by_id("ufo4p").installed.version, "2.2.2a")
        self.assertEqual(st.blockers, [])

    def test_install_from_github(self):
        st = core.build_status(self.settings, self.remote())
        ms = st.by_id("f4mp")
        archive = make_zip(self.t / "served" / "F4Multiplayer-0.29.3-nexus.zip", self.f4mp_zip())

        def fake_download(asset, dest_dir, progress=None):
            dest_dir.mkdir(parents=True, exist_ok=True)
            return Path(shutil.copy2(archive, dest_dir / asset.name))
        said = []
        with mock.patch.object(core.sources, "download", fake_download):
            msg = core.install(ms, st, self.settings, said.append)
        self.assertIn("F4Multiplayer 0.29.3 installed", msg)
        self.assertIn("Backup:", msg)
        after = core.build_status(self.settings, st.remote)
        self.assertEqual(after.by_id("f4mp").state, "ok")
        self.assertEqual(after.updates, [])
        self.assertFalse((self.t / "tmp").exists() and any((self.t / "tmp").iterdir()))      # work folder cleaned up
        self.assertFalse(any((self.t / "cache").iterdir()))                                   # download removed
        self.assertIn("installed", (self.t / "launcher.log").read_text())
        self.assertIn("F4Multiplayer", core.undo_last_install(after))
        self.assertEqual(core.build_status(self.settings, st.remote).by_id("f4mp").state, "update")

    def test_install_from_the_downloads_folder(self):
        remote = self.remote(hfpf="0.8.24")
        st = core.build_status(self.settings, remote)
        ms = st.by_id("hfpf")
        self.assertEqual(ms.state, "update")
        self.assertFalse(ms.can_install)                                   # nothing downloaded yet
        archive = make_zip(self.t / "Downloads" / "High FPS Physics Fix-44798-0-8-24-1790000123.zip",
                           {"F4SE/Plugins/HighFPSPhysicsFix.dll": pe_bytes(self.t, (0, 8, 24, 0)),
                            "F4SE/Plugins/HighFPSPhysicsFix.ini": "defaults\n"})
        # Nexus gave no size for this file, so one written a moment ago may still be downloading
        self.assertFalse(core.build_status(self.settings, remote).by_id("hfpf").can_install)
        os.utime(archive, (time.time() - 60, time.time() - 60))
        st = core.build_status(self.settings, remote)
        ms = st.by_id("hfpf")
        self.assertTrue(ms.can_install)
        msg = core.install(ms, st, self.settings)
        self.assertIn("Kept your settings: HighFPSPhysicsFix.ini", msg)
        self.assertEqual((self.g.plugins / "HighFPSPhysicsFix.ini").read_text(), "mine = 1\n")
        self.assertEqual(core.build_status(self.settings, remote).by_id("hfpf").state, "ok")

    def test_f4se_update_refreshes_the_launcher_swap(self):
        checks.do_swap(self.g.dir)
        remote = self.remote()
        remote.nexus[42147] = [NexusFile("Fallout 4 Script Extender", "0.7.10", "MAIN", 1790000999, 1, None)]
        st = core.build_status(self.settings, remote)
        archive = make_zip(self.t / "f4se.zip", {
            "f4se_0_07_10/f4se_loader.exe": pe_bytes(self.t, (0, 0, 7, 10), extra=b"f4se new"),
            "f4se_0_07_10/f4se_1_11_240.dll": pe_bytes(self.t, (0, 0, 7, 10)),
            "f4se_0_07_10/f4se_readme.txt": "r"})
        core.install(st.by_id("f4se"), st, self.settings, archive=archive)
        self.assertEqual(checks.swap_state(self.g.dir), "active")
        self.assertEqual(core.build_status(self.settings, remote).by_id("f4se").installed.version, "0.7.10")

    def test_first_install_into_an_unmodded_game(self):
        g = FakeGame(self.t / "fresh", modded=False)
        settings = settingsmod.Settings(game_dir=str(g.dir), downloads_dir=str(self.t / "Downloads"))
        with mock.patch.object(core.steam, "game_dirs", return_value=g.dirs):
            st = core.build_status(settings, self.remote())
            self.assertEqual({m.state for m in st.mods}, {"missing"})
            self.assertTrue(st.blockers)                                   # no F4SE yet
            f4se = make_zip(self.t / "f4se.zip", {
                "f4se_0_07_09/f4se_loader.exe": pe_bytes(self.t, (0, 0, 7, 9), extra=b"f4se"),
                "f4se_0_07_09/f4se_1_11_240.dll": pe_bytes(self.t, (0, 0, 7, 9)),
                "f4se_0_07_09/Data/Scripts/F4SE.pex": "pex"})
            core.install(st.by_id("f4se"), st, settings, archive=f4se)
            core.install(st.by_id("f4mp"), st, settings, archive=make_zip(self.t / "f4mp.zip", self.f4mp_zip()))
            st = core.build_status(settings, self.remote())
        self.assertEqual((st.by_id("f4se").state, st.by_id("f4mp").state), ("ok", "ok"))
        self.assertTrue((g.data / "F4SE" / "Plugins" / "F4Multiplayer.dll").exists())
        self.assertTrue((g.data / "Scripts" / "F4SE.pex").exists())

    def test_nothing_is_installed_while_the_game_runs(self):
        st = core.build_status(self.settings, self.remote())
        with mock.patch.object(core.gamemod, "is_running", return_value=True):
            with self.assertRaises(core.ActionError):
                core.install(st.by_id("f4mp"), st, self.settings)
            with self.assertRaises(core.ActionError):
                core.fix("display", st)

    def test_identify_an_archive(self):
        st = core.build_status(self.settings, self.remote())
        z = make_zip(self.t / "unknown-name.zip", self.f4mp_zip())
        self.assertEqual(core.identify(z, st).mod.id, "f4mp")
        self.assertIsNone(core.identify(make_zip(self.t / "other.zip", {"SomeMod.esp": "x"}), st))

    def test_exit_codes_of_the_terminal_mode(self):
        from f4msetup import cli
        st = core.build_status(self.settings, self.remote())
        self.assertEqual(cli.exit_code(st), cli.EXIT_ATTENTION)
        st = core.build_status(self.settings, self.remote(f4mp="0.29.0"))
        self.assertEqual(cli.exit_code(st), cli.EXIT_OK)
        self.assertEqual(cli.exit_code(core.build_status(self.settings, core.Remote(errors=["offline"]))), cli.EXIT_FAILED)


if __name__ == "__main__":
    unittest.main()
