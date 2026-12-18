import hashlib
import io
import json
import stat
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sunset_launcher import releases
from sunset_launcher.backend import Library, OperationError, Runner
from sunset_launcher.catalog import PROJECTS

SOURCE = releases.ReleaseSource("team/layer", (("nvidia", r"-nvidia\.zip$"), ("amd", r"-amd\.zip$")))


def release(tag, *names, prerelease=False, draft=False, repository="team/layer"):
    return {
        "tag_name": tag, "name": f"Layer {tag}", "prerelease": prerelease, "draft": draft,
        "assets": [{"name": name, "size": 10, "digest": "sha256:" + "ab" * 32,
                    "browser_download_url": f"https://github.com/{repository}/releases/download/{tag}/{name}"}
                   for name in names],
    }


def layer_zip(path: Path, top: str, marker_text: bytes, extra: dict | None = None) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{top}/bin/larp.exe", marker_text)
        archive.writestr(f"{top}/README.txt", "read me")
        for name, text in (extra or {}).items():
            archive.writestr(name, text)
    return path


class PickTests(unittest.TestCase):
    def test_the_newest_release_with_a_file_for_the_card(self):
        listed = [
            release("v3", "layer-v3-nvidia.zip", draft=True),
            release("v2-rc", "layer-v2-rc-nvidia.zip", "layer-v2-rc-amd.zip", prerelease=True),
            release("v1", "layer-v1-nvidia.zip", "layer-v1-amd.zip"),
        ]
        asset = releases.pick(listed, SOURCE, "amd")
        self.assertEqual((asset.tag, asset.name, asset.sha256), ("v1", "layer-v1-amd.zip", "ab" * 32))
        # No card known: the first pattern's.
        self.assertEqual(releases.pick(listed, SOURCE, "").name, "layer-v1-nvidia.zip")
        tests = releases.ReleaseSource("team/layer", SOURCE.assets, prereleases=True)
        self.assertEqual(releases.pick(listed, tests, "nvidia").tag, "v2-rc")

    def test_a_file_from_elsewhere_or_none_at_all_is_refused(self):
        with self.assertRaisesRegex(releases.ReleaseError, "no release"):
            releases.pick([release("v1", "layer-v1-nvidia.zip", repository="someone/else")], SOURCE, "nvidia")
        with self.assertRaisesRegex(releases.ReleaseError, "no release"):
            releases.pick([release("v1", "notes.txt")], SOURCE, "nvidia")


    def test_without_pre_releases_githubs_latest_release_comes_first(self):
        asked = []

        def get(source, path, timeout):
            asked.append(path)
            if path == "releases/latest":
                return release("v1", "layer-v1-nvidia.zip")
            raise AssertionError("the list was read")

        with patch.object(releases, "_get", get):
            self.assertEqual(releases.latest(SOURCE, "nvidia").tag, "v1")
        # No file for the card in the latest release: the list decides.
        with patch.object(releases, "_get", lambda source, path, timeout: release("v2", "notes.txt")
                          if path == "releases/latest" else [release("v2", "notes.txt"), release("v1", "layer-v1-amd.zip")]):
            self.assertEqual(releases.latest(SOURCE, "amd").tag, "v1")

    def test_the_card_on_windows_is_read_from_its_display_adapters(self):
        import types

        from sunset_launcher import sysinfo

        keys = {"0000": r"PCI\VEN_8086&DEV_46A6", "0001": r"PCI\VEN_1002&DEV_744C", "Properties": None}

        class Key:
            def __init__(self, name=""):
                self.name = name

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def enum_key(key, index):
            names = list(keys)
            if index >= len(names):
                raise OSError("no more")
            return names[index]

        def query(key, value):
            if keys.get(key.name) is None:
                raise OSError("no value")
            return keys[key.name], 1

        winreg = types.SimpleNamespace(HKEY_LOCAL_MACHINE=object(), EnumKey=enum_key, QueryValueEx=query,
                                       OpenKey=lambda parent, name: Key(name if isinstance(parent, Key) else ""))
        with patch.object(sys, "platform", "win32"), patch.dict(sys.modules, {"winreg": winreg}):
            self.assertEqual(sysinfo.card_vendor(), "amd")
            keys["0002"] = r"PCI\VEN_10DE&DEV_2F04"
            self.assertEqual(sysinfo.card_vendor(), "nvidia")


class FileTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_a_download_is_kept_only_when_it_matches_githubs_sha256(self):
        data = b"zip bytes"
        good = releases.Asset("v1", "v1", "layer.zip", "https://github.com/team/layer/releases/download/v1/layer.zip",
                              len(data), hashlib.sha256(data).hexdigest(), False)
        with patch("urllib.request.urlopen", return_value=io.BytesIO(data)):
            path = releases.download(good, self.root, lambda text: None, lambda: None)
        self.assertEqual(path.read_bytes(), data)
        bad = releases.Asset(**{**good.__dict__, "name": "other.zip", "sha256": "00" * 32})
        with patch("urllib.request.urlopen", return_value=io.BytesIO(data)), \
                self.assertRaisesRegex(releases.ReleaseError, "did not match"):
            releases.download(bad, self.root, lambda text: None, lambda: None)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["layer.zip"])

    def test_unpacking_refuses_what_a_layers_zip_never_holds(self):
        good = layer_zip(self.root / "good.zip", "LarpNeo", b"MZ")
        (self.root / "out").mkdir()
        releases.unpack(good, self.root / "out")
        self.assertEqual(releases.layer_root(self.root / "out", "bin/larp.exe"), self.root / "out" / "LarpNeo")
        for name in ("../escape.txt", "/absolute.txt", "C:/drive.txt"):
            with self.subTest(name=name):
                hostile = layer_zip(self.root / "hostile.zip", "Larp", b"MZ", {name: "x"})
                (into := self.root / "hostile").mkdir(exist_ok=True)
                with self.assertRaisesRegex(releases.ReleaseError, "outside its folder"):
                    releases.unpack(hostile, into)
        with zipfile.ZipFile(self.root / "link.zip", "w") as archive:
            info = zipfile.ZipInfo("Larp/bin/larp.exe")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "/etc/passwd")
        (into := self.root / "link").mkdir()
        with self.assertRaisesRegex(releases.ReleaseError, "is a link"):
            releases.unpack(self.root / "link.zip", into)
        self.assertFalse((self.root / "escape.txt").exists())


class LibraryReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.library = Library(self.root / "launcher")
        self.neo = next(project for project in PROJECTS if project.key == "neo_package")
        self.output = []
        self.runner = Runner(self.output.append)
        self.offered = None

    def offer(self, tag: str, text: bytes):
        """The newest release is `tag`, whose zip holds LarpNeo/bin/larp.exe with `text`."""
        zip_path = layer_zip(self.root / f"{tag}.zip", "LarpNeo", text)
        self.offered = releases.Asset(tag, f"Test {tag}", f"larpcity-neo-{tag}-windows-nvidia-FULL.zip",
                                      "https://github.com/larpcity/larpcity-neo/releases/download/x", 1, "", True)

        def download(asset, folder, output, check, **kwargs):
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / asset.name
            target.write_bytes(zip_path.read_bytes())
            return target

        return patch.multiple(releases, latest=lambda source, vendor, **kwargs: self.offered, download=download)

    def larp(self) -> bytes:
        return (self.library.source(self.neo) / "bin" / "larp.exe").read_bytes()

    def test_install_downloads_the_newest_release_and_update_takes_a_newer_one(self):
        self.assertIsNotNone(self.neo.release)
        self.assertEqual(self.neo.page, "https://github.com/larpcity/larpcity-neo/releases")
        with self.offer("neo-t4", b"MZ t4"):
            self.library.prepare_source(self.neo, self.runner)
            self.assertEqual((self.larp(), self.library.release_tag(self.neo)), (b"MZ t4", "neo-t4"))
            self.library.build(self.neo, False, self.runner)
            self.assertEqual(self.library.check_update(self.neo, self.runner).status, "Up to date")
            # The same release again downloads nothing.
            self.output.clear()
            self.library.build(self.neo, True, self.runner)
            self.assertIn("The checkout already holds it.\n", self.output)
        with self.offer("neo-t5", b"MZ t5"):
            check = self.library.check_update(self.neo, self.runner)
            self.assertEqual((check.revision, check.status), ("neo-t5", "Update available"))
            revision = self.library.build(self.neo, True, self.runner)
        self.assertEqual((self.larp(), self.library.release_tag(self.neo)), (b"MZ t5", "neo-t5"))
        self.assertEqual(self.library.revision(self.neo), revision)
        record = json.loads((self.library.project_dir(self.neo) / "release.json").read_text(encoding="utf-8"))
        self.assertEqual(record["asset"], "larpcity-neo-neo-t5-windows-nvidia-FULL.zip")
        # Nothing of the download is left behind.
        self.assertEqual([path.name for path in self.library.project_dir(self.neo).glob(".release-*")], [])

    def test_a_zip_without_the_layers_folder_is_not_imported(self):
        with self.offer("neo-t4", b"MZ"):
            zip_path = self.root / "neo-t4.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("LarpNeo/README.txt", "no program")
            with self.assertRaisesRegex(OperationError, "no one folder with bin/larp.exe"):
                self.library.prepare_source(self.neo, self.runner)
        self.assertEqual(self.library.release_tag(self.neo), "")

    def test_prebuilt_larp_and_dilih_come_from_their_releases(self):
        by_key = {project.key: project for project in PROJECTS}
        self.assertEqual(by_key["cnf_package"].release.repository, "larpcity/larp")
        self.assertEqual(by_key["dilih_package"].release.repository, "RicerBoy/DropItLikeItsHot")
        names = {
            "cnf_package": ("larp-v1.3.0-windows-FULL.zip", "larp-v1.3.0-amd-windows-amd-FULL.zip",
                            ("larp-v1.3.0-windows-UPDATE.zip", "larp-v1.3.0-linux-linux-FULL.zip")),
            "neo_package": ("larpcity-neo-t4-windows-nvidia-FULL.zip", "larpcity-neo-t4-windows-amd-FULL.zip", ()),
            "dilih_package": ("Larp-dilih-1.2.4.3.zip", "Larp-dilih-1.2.4.3.zip", ()),
        }
        for key, (nvidia, amd, others) in names.items():
            source = by_key[key].release
            listed = [release("v1", *others, nvidia, amd, repository=source.repository)]
            with self.subTest(key=key):
                self.assertEqual(releases.pick(listed, source, "nvidia").name, nvidia)
                self.assertEqual(releases.pick(listed, source, "amd").name, amd)
        # larp-more-better's test releases: the whole zip, not the drop-in that only updates an older folder, and
        # the one published last, which GitHub can list after older ones.
        source = by_key["more_better_package"].release
        self.assertEqual(source.repository, "larp-more-better/larp-more-better")
        self.assertTrue(source.prereleases)
        listed = [
            dict(release("v0.7.0-experimental", "LarpMoreBetter-0.7.0-experimental.zip", prerelease=True,
                         repository=source.repository), published_at="2026-12-18T06:01:27Z"),
            dict(release("v0.7.0-hotfix2", "LarpMoreBetter-0.7.0-hotfix2-dropin.zip",
                         "LarpMoreBetter-0.7.0-hotfix2.SHA256SUMS.txt", "LarpMoreBetter-0.7.0-hotfix2.zip",
                         prerelease=True, repository=source.repository), published_at="2026-12-18T10:43:42Z"),
            dict(release("v0.7.0-hotfix1", "LarpMoreBetter-0.7.0-hotfix1.zip", prerelease=True,
                         repository=source.repository), published_at="2026-12-18T08:20:28Z"),
        ]
        asset = releases.pick(listed, source, "nvidia")
        self.assertEqual((asset.tag, asset.name), ("v0.7.0-hotfix2", "LarpMoreBetter-0.7.0-hotfix2.zip"))
        # Gimzzy and Whiplash have no releases: their zips are still chosen by hand.
        for key in ("gimzzy", "gimzzy_package", "whiplash_nvidia", "whiplash_amd"):
            self.assertIsNone(by_key[key].release, key)


if __name__ == "__main__":
    unittest.main()
