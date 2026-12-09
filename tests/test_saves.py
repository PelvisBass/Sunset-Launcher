import stat
import unittest
import zipfile
from dataclasses import replace as dataclass_replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sunset_launcher import saves
from sunset_launcher.backend import Library, Runner, recipe_for
from sunset_launcher.catalog import PROJECTS

TITLE = "7952987A"
SLOTS = f"saves/{saves.USER}/{saves.scid(TITLE)}"


def write_save(folder: Path, progress: str, settings: str = "settings") -> Path:
    """A title's data folder as the layers keep it: a progress container, the game's settings and storage."""
    files = {
        f"{SLOTS}/Player~333dc56ddffd8ea0/v10/0": progress,
        f"{SLOTS}/Player~333dc56ddffd8ea0/v10/manifest": "manifest",
        f"{SLOTS}/SettingsProfileSettings~0b4e25fca06268d0/v1/0": settings,
        "storage/cloudpers/state": progress,
        "storage/settings/settings.xml": "<xml/>",
        "temp/telemetrycache.dat": "temp",
    }
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


def progress(folder: Path) -> str:
    return (folder / f"{SLOTS}/Player~333dc56ddffd8ea0/v10/0").read_text(encoding="utf-8")


def settings(folder: Path) -> str:
    return (folder / f"{SLOTS}/SettingsProfileSettings~0b4e25fca06268d0/v1/0").read_text(encoding="utf-8")


class SaveTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_titles_are_listed_and_a_fingerprint_leaves_the_games_settings_out(self):
        data = self.root / "data"
        write_save(data / TITLE, "level 3")
        (data / "cache").mkdir()
        (data / "ABCDEF01").mkdir()  # A title folder without a save
        [found] = saves.titles(data)
        self.assertEqual((found.title, found.folder), (TITLE, data / TITLE))
        self.assertGreater(found.size, 0)
        other = write_save(self.root / "other" / TITLE, "level 3", settings="other settings")
        self.assertEqual(saves.fingerprint(data / TITLE), saves.fingerprint(other))
        write_save(other, "level 4")
        self.assertNotEqual(saves.fingerprint(data / TITLE), saves.fingerprint(other))
        self.assertEqual(saves.fingerprint(self.root / "none"), "")

    def test_an_export_imports_in_place_of_a_save_which_keeps_its_settings_and_is_backed_up(self):
        mine = write_save(self.root / "a" / TITLE, "level 9", settings="a's settings")
        theirs = write_save(self.root / "b" / TITLE, "level 2", settings="b's settings")
        exported = saves.export(mine, self.root / "share" / "save.zip")
        with zipfile.ZipFile(exported) as archive:
            names = archive.namelist()
        # Darner's layout: saves/ and storage/, without the game's settings or temp.
        self.assertIn(f"{SLOTS}/Player~333dc56ddffd8ea0/v10/0", names)
        self.assertIn("storage/cloudpers/state", names)
        self.assertFalse(any("SettingsProfileSettings" in name or name.startswith("temp") for name in names))

        backup = saves.replace(theirs, saves.read_zip(exported, TITLE), self.root / "backups", "before import")
        self.assertEqual((progress(theirs), settings(theirs)), ("level 9", "b's settings"))
        self.assertEqual((theirs / "storage/cloudpers/state").read_text(encoding="utf-8"), "level 9")
        self.assertEqual(saves.fingerprint(theirs), saves.fingerprint(mine))
        self.assertEqual([item.path for item in saves.backups(self.root / "backups")], [backup])
        restored = self.root / "restored" / TITLE
        saves.replace(restored, saves.read_zip(backup, TITLE), self.root / "backups", "x")
        self.assertEqual(progress(restored), "level 2")
        self.assertFalse(any(path.name.startswith(".save-") for path in theirs.iterdir()))

    def test_zips_made_by_hand_read_and_hostile_ones_are_refused(self):
        def make(entries, name="x.zip", link=None):
            path = self.root / name
            with zipfile.ZipFile(path, "w") as archive:
                for entry, data in entries.items():
                    archive.writestr(entry, data)
                if link:
                    info = zipfile.ZipInfo(link)
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(info, "/etc/passwd")
            return path

        # A folder around the save, a zip starting at the container, and Windows' backslashes.
        for entries in (
            {f"My save/{SLOTS}/Player~333dc56ddffd8ea0/v10/0": "a", "My save/readme.txt": "hi"},
            {"Player~333dc56ddffd8ea0/v10/0": "a"},
            {f"Saves\\{saves.USER}\\{saves.scid(TITLE)}\\Player~333dc56ddffd8ea0\\v10\\0": "a"},
        ):
            with self.subTest(entries=list(entries)):
                files = saves.read_zip(make(entries), TITLE)
                self.assertEqual(list(map(str, files)), [f"{SLOTS}/Player~333dc56ddffd8ea0/v10/0"])
        for entries, link in (
            ({"saves/../../outside": "x"}, None),
            ({"/saves/x/../../../y": "x"}, None),
            ({f"{SLOTS}/Player~333dc56ddffd8ea0/v10/0": "a"}, f"{SLOTS}/link"),
            ({"readme.txt": "no save"}, None),
            ({"saves": "a file where the folder goes"}, None),
        ):
            with self.subTest(entries=list(entries), link=link), self.assertRaises(saves.SaveError):
                saves.read_zip(make(entries, link=link), TITLE)
        (self.root / "broken.zip").write_bytes(b"not a zip")
        with self.assertRaises(saves.SaveError):
            saves.read_zip(self.root / "broken.zip", TITLE)

    def test_a_failed_swap_leaves_the_save_as_it_was(self):
        target = write_save(self.root / "a" / TITLE, "level 1")
        files = saves.read_folder(write_save(self.root / "b" / TITLE, "level 5"))
        real_rename = Path.rename

        def rename(self, to):
            if Path(to) == target / "storage" and "prepared" in str(self):
                raise OSError("disk full")
            return real_rename(self, to)

        with patch.object(Path, "rename", rename), self.assertRaisesRegex(saves.SaveError, "unchanged"):
            saves.replace(target, files, self.root / "backups", "before")
        self.assertEqual(progress(target), "level 1")
        self.assertEqual((target / "storage/cloudpers/state").read_text(encoding="utf-8"), "level 1")
        self.assertFalse(any(path.name.startswith(".save-") for path in target.iterdir()))

    def test_automatic_backups_skip_an_unchanged_save_and_are_pruned(self):
        folder = write_save(self.root / TITLE, "level 1")
        to = self.root / "backups"
        first = saves.back_up(folder, to, "before")
        self.assertEqual(saves.back_up(folder, to, "before"), first)
        manual = saves.back_up(folder, to, saves.MANUAL)
        self.assertNotEqual(manual, first)
        with patch.object(saves, "KEEP_AUTOMATIC", 2):
            for level in range(2, 6):
                write_save(folder, f"level {level}")
                with patch.object(saves, "_stamp", return_value=f"2030-01-0{level} 00-00-00"):
                    saves.back_up(folder, to, "before")
        kept = saves.backups(to)
        self.assertEqual(sum(not item.manual for item in kept), 2)
        self.assertIn(manual, [item.path for item in kept])


class SharingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.library = Library(Path(directory.name))
        by_key = {project.key: project for project in PROJECTS}
        self.darner, self.larp, self.whiplash = by_key["nvidia"], by_key["cnf"], by_key["whiplash_amd"]
        self.projects = (self.darner, self.larp, self.whiplash)
        self.output = []

    def folder(self, project):
        return self.library.save_data(project) / TITLE

    def sync(self, project):
        self.library.sync_saves(project, self.projects, Runner(self.output.append))

    def test_where_each_layer_keeps_its_saves(self):
        by_key = {project.key: project for project in PROJECTS}
        self.assertEqual(self.library.save_data(by_key["nvidia"]), self.library.project_dir(by_key["nvidia"]) / "runtime" / "data")
        if recipe_for(by_key["xmem_nvidia"]) is not None:  # Linux only
            self.assertEqual(self.library.save_data(by_key["xmem_nvidia"]), self.library.source(by_key["xmem_nvidia"]) / "local" / "data")
        self.assertIsNone(self.library.save_data(dataclass_replace(by_key["nvidia"], recipes={})))

    def test_a_shared_save_follows_the_layer_played_last_and_a_blank_profile_never_wins(self):
        write_save(self.folder(self.darner), "level 7", settings="darner's")
        write_save(self.folder(self.larp), "level 1", settings="larp's")
        self.library.share_saves(TITLE, [self.darner, self.larp, self.whiplash], self.darner)
        self.assertEqual((progress(self.folder(self.larp)), settings(self.folder(self.larp))), ("level 7", "larp's"))
        self.assertEqual(progress(self.folder(self.whiplash)), "level 7")
        self.assertTrue(saves.backups(self.library.save_backups(self.larp, TITLE)))

        # Played in larp: Darner gets it at its next launch, Whiplash at its own.
        write_save(self.folder(self.larp), "level 8", settings="larp's")
        self.sync(self.darner)
        self.assertEqual((progress(self.folder(self.darner)), settings(self.folder(self.darner))), ("level 8", "darner's"))
        self.sync(self.whiplash)
        self.assertEqual(progress(self.folder(self.whiplash)), "level 8")
        # A launch with nothing new copies nothing.
        before = len(saves.backups(self.library.save_backups(self.darner, TITLE)))
        self.sync(self.darner)
        self.assertEqual(len(saves.backups(self.library.save_backups(self.darner, TITLE))), before)

    def test_two_layers_changed_apart_is_a_conflict_until_one_is_picked(self):
        write_save(self.folder(self.darner), "level 7")
        self.library.share_saves(TITLE, [self.darner, self.larp], self.darner)
        write_save(self.folder(self.darner), "darner's way")
        write_save(self.folder(self.larp), "larp's way")
        self.sync(self.larp)
        self.assertEqual((progress(self.folder(self.darner)), progress(self.folder(self.larp))),
                         ("darner's way", "larp's way"))
        self.assertIn("neither was copied", "".join(self.output))
        self.assertEqual(saves.load_shares(self.library.shares_file())[TITLE].conflict, ["nvidia", "cnf"])
        self.sync(self.darner)  # Still a conflict
        self.assertEqual(progress(self.folder(self.darner)), "darner's way")
        # Picking larp's settles it.
        self.library.share_saves(TITLE, [self.darner, self.larp], self.larp)
        self.assertEqual(progress(self.folder(self.darner)), "larp's way")
        self.assertEqual(saves.load_shares(self.library.shares_file())[TITLE].conflict, [])

    def test_a_layer_first_started_after_sharing_gets_the_save_instead_of_its_blank_profile(self):
        write_save(self.folder(self.darner), "level 7")
        self.library.share_saves(TITLE, [self.darner, self.larp], self.darner)
        # larp's first start wrote a blank profile over what it was given.
        write_save(self.folder(self.larp), "blank")
        self.sync(self.darner)
        # larp's is the one save that changed, so it is the one shared: a blank profile is a played save as far as
        # anything can tell. Its backups hold Darner's earlier save.
        self.assertEqual(progress(self.folder(self.darner)), "blank")
        [backup] = saves.backups(self.library.save_backups(self.darner, TITLE))
        self.assertEqual(saves.read_zip(backup.path, TITLE)[
            saves.PurePosixPath(f"{SLOTS}/Player~333dc56ddffd8ea0/v10/0")], b"level 7")

    def test_a_layer_started_once_but_never_saved_has_no_save_and_takes_a_shared_one(self):
        # A first start makes the save folders, and the game's settings, before anything is saved.
        empty = self.folder(self.whiplash)
        (empty / SLOTS).mkdir(parents=True)
        settings_file = empty / f"{SLOTS}/SettingsProfileSettings~0b4e25fca06268d0/v1/0"
        settings_file.parent.mkdir(parents=True)
        settings_file.write_text("whiplash's", encoding="utf-8")
        (empty / "storage" / "cloudpers").mkdir(parents=True)
        self.assertEqual(saves.titles(empty.parent), [])
        self.assertEqual(saves.fingerprint(empty), "")
        with self.assertRaises(saves.SaveError):
            self.library.share_saves(TITLE, [self.whiplash, self.larp], self.whiplash)
        write_save(self.folder(self.larp), "level 5")
        self.library.share_saves(TITLE, [self.larp, self.whiplash], self.larp)
        self.assertEqual((progress(empty), settings(empty)), ("level 5", "whiplash's"))
        self.assertEqual(saves.backups(self.library.save_backups(self.whiplash, TITLE)), [])

    def test_stopping_sharing_leaves_each_layer_its_save(self):
        write_save(self.folder(self.darner), "level 7")
        self.library.share_saves(TITLE, [self.darner, self.larp], self.darner)
        self.library.stop_sharing(TITLE)
        write_save(self.folder(self.darner), "level 8")
        self.sync(self.larp)
        self.assertEqual(progress(self.folder(self.larp)), "level 7")
        self.assertEqual(saves.load_shares(self.library.shares_file()), {})


if __name__ == "__main__":
    unittest.main()
