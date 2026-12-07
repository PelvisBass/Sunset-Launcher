"""Exercise cache measurement and cleanup in isolated runtime directories."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sunset_launcher.backend import Library, Runner
from sunset_launcher.catalog import PROJECTS
from sunset_launcher.proton import proton_game_path
from sunset_launcher.shader_cache import WINE_LOCAL_APP_DATA, configure_shader_cache


class ShaderCacheTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.library = Library(self.root / "Launcher data")
        self.projects = {project.key: project for project in PROJECTS}
        self.runner = Runner(lambda _: None)

    def write(self, path: Path, contents: bytes = b"abcd") -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def test_victory_family_removes_only_recognized_cache_files(self):
        project = self.projects["tuff"]
        cache = self.library.project_dir(project) / "runtime/cache"
        removed = [
            self.write(cache / "shaders/ab" / ("c" * 62), b"VSH1"),
            self.write(cache / "shaders" / ("b" * 16) / "af" / ("d" * 62), b"VSH1"),
            self.write(cache / "pipelines/host-pipelines.bin"),
            self.write(self.library.source(project) / "vkd3d-proton.cache", b"VKS\x04"),
        ]
        preserved = [
            self.write(cache / "images/module.dll"),
            self.write(cache / "shaders/notes.txt"),
            self.write(cache / "shaders/ad" / ("c" * 62), b"not a shader"),
            self.write(self.library.project_dir(project) / "runtime/data/save.bin"),
            self.write(self.library.project_dir(self.projects["tuff"]) / "runtime/cache/shaders/ab" / ("f" * 62)),
            self.write(self.library.source(project) / "vkd3d-proton.cache.write", b"user file"),
        ]
        # The layer's own GPU driver cache counts too, and goes with a clear.
        removed.append(self.write(self.library.project_dir(project) / "runtime/gpu-cache/nvidia/GLCache/x/y.toc", b"abcdef"))
        with patch.object(sys, "platform", "linux"):
            # A measure goes by names; a clear reads each header, so the three named like cache files stay.
            self.assertEqual(self.library.shader_usage(project, self.runner), 22 + 12 + 4 + 9)
            self.assertEqual(self.library.clear_shader_cache(project, self.runner), 12 + 4 + 9)
        self.assertTrue(all(not path.exists() for path in removed))
        self.assertTrue(all(path.is_file() for path in preserved))

    def test_larp_clears_its_compiled_pipelines_and_keeps_the_lists_it_warms_from(self):
        project = self.projects["cnf"]
        pipelines = self.library.project_dir(project) / "runtime/cache/pipelines"
        windows = pipelines / f"blobs-windows-v1-{'a' * 64}-{'0' * 15}1-plain"
        wine = pipelines / "blobs-fc655974c51ad4fc"
        removed = [
            self.write(windows / "c4" / ("5" * 30), b"VICBLOB1" + b"x" * 24),
            self.write(windows / "warm-manifest-v1.bin", b"VICMAN01"),
            self.write(wine / "0a" / ("b" * 30), b"VICBLOB1"),
            self.write(wine / "0a" / f"{'c' * 30}.4242.tmp", b""),
            self.write(wine / "warm-manifest-v1.4242.tmp", b""),
            self.write(pipelines / "blobs/ff" / ("e" * 30), b"VICBLOB1"),
        ]
        preserved = [
            self.write(pipelines / "created-pipelines.bin", b"VICPSOS1"),
            self.write(pipelines / "created-shaders.bin", b"VICPSHD1"),
            self.write(pipelines / "quad-pipelines.txt"),
            self.write(pipelines / "drawn-pipelines.txt"),
            self.write(wine / "notes.txt"),
            self.write(pipelines / "mine/0a" / ("b" * 30), b"VICBLOB1"),
        ]
        # A measure goes by the blob's name; a clear reads its header first.
        foreign = self.write(wine / "0b" / ("d" * 30), b"not a blob")
        preserved.append(foreign)
        empty = wine / "1f"
        empty.mkdir()
        outside = self.write(self.root / "outside/0c" / ("f" * 30), b"VICBLOB1")
        try:
            (pipelines / "blobs-linked").symlink_to(outside.parent.parent, target_is_directory=True)
        except OSError:
            pass
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(self.library.shader_usage(project, self.runner), 32 + 8 + 8 + 8 + 10)
            self.assertEqual(self.library.clear_shader_cache(project, self.runner), 10)
        self.assertTrue(all(not path.exists() for path in removed))
        self.assertTrue(all(path.is_file() for path in preserved))
        self.assertTrue(outside.is_file())
        # The folders the clear emptied go too; one still holding a file stays.
        self.assertFalse(windows.exists())
        self.assertFalse((pipelines / "blobs").exists())
        self.assertFalse(empty.exists())
        self.assertFalse((wine / "0a").exists())
        self.assertTrue((wine / "0b").is_dir())

    def test_the_cache_in_the_prefix_does_not_follow_symlinks(self):
        project = self.projects["tuff"]
        cache = self.library.prefix(project) / WINE_LOCAL_APP_DATA / "victory/cache"
        shader = self.write(cache / "shaders/ab" / ("c" * 62), b"VSH1")
        other = self.write(self.root / "outside" / ("d" * 62), b"VSH1")
        link = cache / "shaders/ab" / ("e" * 62)
        try:
            link.symlink_to(other)
        except OSError as error:
            self.skipTest(f"Symlinks are unavailable: {error}")
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(self.library.shader_usage(project, self.runner), 4)
            self.assertEqual(self.library.clear_shader_cache(project, self.runner), 0)
        self.assertFalse(shader.exists())
        self.assertTrue(other.exists())
        self.assertTrue(link.is_symlink())

    def test_launch_configures_isolated_cache_and_honors_explicit_overrides(self):
        project = self.projects["tuff"]
        path = self.library.project_dir(project)
        configure_shader_cache(project.recipes["windows"], path, native := {})
        self.assertEqual(native["VICTORY_CACHE_DIR"], str(path / "runtime/cache"))
        if os.name != "nt":
            configure_shader_cache(project.recipes["linux"], path, proton := {})
            self.assertEqual(proton["VICTORY_CACHE_DIR"], proton_game_path(path / "runtime/cache"))
        configure_shader_cache(project.recipes["windows"], path, customized := {"VICTORY_CACHE_DIR": "custom"})
        self.assertEqual(customized["VICTORY_CACHE_DIR"], "custom")
