"""Exercise the launcher with local Git repositories and Python build commands."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sunset_launcher import backend
from sunset_launcher.backend import (
    Library, OperationError, Runner, SetupRequired, WarmupProgress, expand_command, parse_launch_options,
    parse_warmup_progress, recipe_for, UpdateCheck,
    split_windows_options,
)
from sunset_launcher.catalog import PROJECTS, Recipe, Step


def recipe_for_host(key, host):
    return next(project for project in PROJECTS if project.key == key).recipes[host]


class RecipeTests(unittest.TestCase):
    def test_one_executable_path_is_valid_for_every_project(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            game = folder / "Game with spaces.exe"
            game.touch()
            library = Library(folder)
            for project in PROJECTS:
                with self.subTest(project=project.name):
                    self.assertEqual(library.game_path(project, str(game)), game)
                    if project.game_input == "either":
                        self.assertEqual(library.game_path(project, str(folder)), folder)
                    else:
                        with self.assertRaisesRegex(OperationError, "Choose the game executable"):
                            library.game_path(project, str(folder))

    def test_linux_and_windows_runtime_selection(self):
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(
                [recipe_for(project).runtime for project in PROJECTS],
                ["proton", "proton", "managed", "managed", "proton", "proton", "proton", "proton", "proton", "proton", "proton",
                 "proton", "proton", "proton", "proton", "proton", "proton", "managed", "managed", "proton", "proton"],
            )
        with patch.object(sys, "platform", "win32"):
            self.assertEqual(
                {project.key: recipe_for(project) and recipe_for(project).runtime for project in PROJECTS},
                {"nvidia": "native",
                 "tuff": "native", "xmem": None, "xmem_nvidia": None, "razda4a": "native",
                 "miranda": "native", "nvidia_rt": "native", "cnf": "native", "cnf_package": "native", "gimzzy": "native", "gimzzy_package": "native",
                 "dilih_package": "native", "neo_package": "native", "minixs": "native", "vodka": "native", "more_better": "native",
                 "more_better_package": "native", "mythical": None, "nativ64": None,
                 "whiplash_nvidia": "native", "whiplash_amd": "native"},
            )
        with patch.object(sys, "platform", "darwin"):
            self.assertTrue(all(recipe_for(project) is None for project in PROJECTS))


    def test_package_version_matches_the_project_metadata(self):
        import re
        from sunset_launcher import __version__

        metadata = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'^version = "([^"]+)"', metadata, re.MULTILINE)[1], __version__)

    def test_launch_options_split_leading_settings_from_arguments(self):
        self.assertEqual(parse_launch_options(""), ({}, []))
        self.assertEqual(
            parse_launch_options('XCL_NETWORK=1 DXVK_HUD="fps,frametimes" --console series-s A=B'),
            ({"XCL_NETWORK": "1", "DXVK_HUD": "fps,frametimes"}, ["--console", "series-s", "A=B"]),
        )
        with self.assertRaisesRegex(OperationError, "launch options"):
            parse_launch_options('--log-file "unclosed')

    def test_windows_options_keep_backslashes_and_remove_quotes(self):
        self.assertEqual(
            split_windows_options(r"""A="x y" B='it is' --log-file C:\Games\log.txt "C:\My Games\a b" '' x"""),
            ["A=x y", "B=it is", "--log-file", r"C:\Games\log.txt", r"C:\My Games\a b", "", "x"],
        )
        with patch.object(os, "name", "nt"):
            self.assertEqual(
                parse_launch_options("SUNSET_OPTION='two words' --fast 'quoted arg'"),
                ({"SUNSET_OPTION": "two words"}, ["--fast", "quoted arg"]),
            )
            with self.assertRaisesRegex(OperationError, "launch options"):
                parse_launch_options('--log-file "unclosed')

    def test_warm_up_progress_lines_from_each_layer(self):
        cases = {
            "precompiling 41906 shaders into C:\\cache (15 compile threads; 4 memory windows)":
                WarmupProgress(0, 41906, "shaders"),
            "  12000/41906 (95 s)": WarmupProgress(12000, 41906, "shaders"),
            "Z:\\Games\\Title\\data\\pack.bin: 812 of 4120 containers (19%), 31 s; all files so far: 2 cached":
                WarmupProgress(812, 4120, "containers", "pack.bin"),
            "/games/title/pipelines.pak: 5 of 90 pipelines (5%), 3 s": WarmupProgress(5, 90, "pipelines", "pipelines.pak"),
            "4000 shaders in the cache, 52 s": WarmupProgress(4000, None, "shaders"),
            "88629 pipelines known, 20 made before (56280b89f0ca09bd), 0 bad; 88609 to make, 8 processes":
                WarmupProgress(0, 88609, "pipelines", "pipelines"),
            "40 of 88609, 12 s": WarmupProgress(40, 88609, "pipelines", "pipelines"),
            # victory-fork's `victory warm` names its phase, and says "made before by this program".
            "83500 pipelines known, 0 made before by this program (ab12: translator and driver, then the program's "
            "path), 0 bad; 83500 to make, 28 processes": WarmupProgress(0, 83500, "pipelines", "pipelines"),
            "shaders: 400 of 9000, 12 s": WarmupProgress(400, 9000, "shaders", "shaders"),
            # DexNom's `victory warm`.
            "    12 s  4000 shaders": WarmupProgress(4000, None, "shaders"),
            "20 made in 5 s (0 have no host pipeline, 0 ended their process); ms each: median 23.3": None,
            "cache        /games/cache (512 MB)": None,
            "containers   10 in 1.0 s: 10 already cached, 0 translated, 0 refused": None,
        }
        for line, expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(parse_warmup_progress(line + "\n"), expected)

    def test_warm_up_is_offered_only_where_upstream_has_one(self):
        kinds = {
            project.key: {recipe.warmup_progress for recipe in project.recipes.values()}
            for project in PROJECTS if any(recipe.warmup for recipe in project.recipes.values())
        }
        self.assertEqual(kinds, {
            "nvidia": {"count"},
            "tuff": {"count"}, "razda4a": {"count"},
            "xmem": {"count"}, "xmem_nvidia": {"count"}, "miranda": {"count"}, "nvidia_rt": {"count"}, "whiplash_nvidia": {"count"}, "whiplash_amd": {"count"},
        })
        values = {"artifact": "layer.exe", "game": "Game.exe", "game_dir": "Games", "venv_python": "python"}
        self.assertEqual(expand_command(recipe_for_host("razda4a", "windows").warmup, values, ["--jobs", "4"]),
                         ["layer.exe", "shaders", "Games", "--jobs", "4"])

    def test_console_settings_are_for_the_offered_consoles(self):
        for project in PROJECTS:
            for host, recipe in project.recipes.items():
                with self.subTest(project=project.key, host=host):
                    self.assertTrue(set(dict(recipe.console_args)) <= set(recipe.console_modes))
                    self.assertTrue(set(dict(recipe.console_env_values)) <= set(recipe.console_modes))
                    self.assertEqual(bool(recipe.console_env_values), bool(recipe.console_env))

    def test_razda4a_builds_its_source_branch_with_its_launchers_settings(self):
        project = next(project for project in PROJECTS if project.key == "razda4a")
        self.assertEqual((project.repository, project.branch), ("https://github.com/crossducking/RAZDA4A-ENGINE", "dev"))
        for host, recipe in project.recipes.items():
            with self.subTest(host=host):
                self.assertTrue(recipe.fidelityfx)
                self.assertEqual(recipe.artifact.rsplit("/", 1)[-1], "victory.exe")
                env = dict(recipe.launch_env)
                self.assertEqual(len(env), len(recipe.launch_env), "a setting is listed twice")
                self.assertEqual((env["VICTORY_FSR_PC"], env["VICTORY_THIN_THREADS"], env["VICTORY_FILE_PHYSICAL"]),
                                 ("1", "5", "0"))

    def test_broadside_rt_is_the_renamed_rt_fork_and_old_checkouts_follow(self):
        project = next(project for project in PROJECTS if project.key == "nvidia_rt")
        self.assertEqual((project.name, project.repository), ("Broadside-RT", "https://github.com/Kemerd/Broadside-RT"))
        self.assertIn("https://github.com/Kemerd/VIctory-NVIDIA-RT", project.previous_repositories)
        self.assertTrue(project.setup_url.startswith(project.repository))

    def test_console_choices_per_layer(self):
        modes = {project.key: {recipe.console_modes for recipe in project.recipes.values()} for project in PROJECTS}
        self.assertEqual(modes["razda4a"], {("series-s", "series-x")})  # Its launchers start Series S
        for key in ("nvidia", "nvidia_rt", "tuff", "miranda", "whiplash_nvidia"):
            self.assertEqual(modes[key], {()}, key)  # The in-game F1 menu's saved console wins over `play`'s
        for key in ("whiplash_amd", "cnf", "gimzzy", "gimzzy_package", "dilih_package", "neo_package", "minixs", "vodka", "more_better",
                    "more_better_package"):
            self.assertEqual(modes[key], {("series-x", "series-s")}, key)

    def test_launch_arguments_go_where_each_layer_reads_them(self):
        values = {"artifact": "layer.exe", "game": "Game.exe", "game_dir": "Games", "venv_python": "python",
                  "console_mode": "series-s"}
        options = ["--flag", "value"]
        expected = {
            "razda4a": ["layer.exe", "run", "Game.exe", "--console", "series-s", "--execute", "--flag", "value"],
            "nvidia": ["layer.exe", "play", "Game.exe", "--flag", "value"],
            "tuff": ["layer.exe", "play", "Game.exe", "--flag", "value"],
            "miranda": ["layer.exe", "play", "Game.exe", "--flag", "value"],
            "xmem": ["env", "GAME=Games", "bash", "run.sh", "play", "CONSOLE=series-s", "--flag", "value"],
            "xmem_nvidia": ["env", "GAME=Games", "bash", "run.sh", "play", "CONSOLE=series-s", "--flag", "value"],
            "nvidia_rt": ["layer.exe", "play", "Game.exe", "--flag", "value"],
            "whiplash_nvidia": ["layer.exe", "play", "Game.exe", "--flag", "value"],
            "whiplash_amd": ["layer.exe", "run", "Game.exe", "--console", "series-s", "--execute", "--flag", "value"],
            "cnf": ["layer.exe", "run", "Game.exe", "--execute", "--console", "series-s", "--flag", "value", "--", "-skipToIIS"],
            "cnf_package": ["layer.exe", "run", "Game.exe", "--execute", "--console", "series-s", "--flag", "value", "--",
                            "-skipToIIS"],
        }
        # Gimzzy's larp, larp-dilih and MiniXS (its `run`) run as CNF's larp does.
        for key in ("gimzzy", "gimzzy_package", "dilih_package", "neo_package", "minixs", "vodka", "more_better",
                    "more_better_package"):
            expected[key] = expected["cnf"]
        expected["mythical"] = ["env", "GAME_DIR=Games", "CONSOLE=series-s", "bash", "start.sh", "--flag", "value"]
        expected["nativ64"] = ["bash", "run.sh", "--flag", "value"]
        for project in PROJECTS:
            for host, recipe in project.recipes.items():
                with self.subTest(project=project.name, host=host):
                    self.assertTrue(recipe.options_hint)
                    self.assertEqual(expand_command(recipe.command, values, options), expected[project.key])
                    self.assertNotIn("{options}", expand_command(recipe.command, values))


class BundleHostTests(unittest.TestCase):
    def test_frozen_launcher_uses_system_python(self):
        available = {"python3": "/example/python3", "python": "/example/python"}

        def locate(command, *, path):
            self.assertEqual(path, "/example/host-bin")
            return available.get(command)

        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(backend, "host_environment", return_value={"PATH": "/example/host-bin"}),
            patch.object(shutil, "which", side_effect=locate),
        ):
            self.assertEqual(backend.host_python(), available["python3"])
            del available["python3"]
            self.assertEqual(backend.host_python(), available["python"])
            available.clear()
            self.assertIsNone(backend.host_python())

    def test_source_uses_its_current_python_and_environment(self):
        environment = {"LD_LIBRARY_PATH": "/example/libraries", "QT_PLUGIN_PATH": "/example/qt"}
        with patch.object(sys, "frozen", False, create=True):
            self.assertEqual(backend.host_python(), sys.executable)
            self.assertEqual(backend.host_environment(environment), environment)

    def test_frozen_linux_restores_the_host_loader_and_filters_bundled_qt_paths(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            bundle = root / "bundle"
            host_qt = root / "bundle-external" / "qt"
            host_bin = root / "system-bin"
            cargo_home = root / "cargo"
            local_bin = root / ".local/bin"
            for path in (cargo_home / "bin", local_bin):
                path.mkdir(parents=True)
            environment = {
                "LD_LIBRARY_PATH": str(bundle),
                "LD_LIBRARY_PATH_ORIG": str(root / "system-libraries"),
                "QT_PLUGIN_PATH": os.pathsep.join((str(bundle / "plugins"), str(host_qt))),
                "QML_IMPORT_PATH": str(bundle / "qml"),
                "QML2_IMPORT_PATH": str(host_qt),
                "OTHER_TOOL_SETTING": "keep",
                "PATH": str(host_bin),
                "CARGO_HOME": str(cargo_home),
            }
            with (
                patch.object(Path, "home", return_value=root),
                patch.object(sys, "platform", "linux"),
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle), create=True),
            ):
                restored = backend.host_environment(environment)
                self.assertEqual(restored["LD_LIBRARY_PATH"], environment["LD_LIBRARY_PATH_ORIG"])
                self.assertEqual(restored["QT_PLUGIN_PATH"], str(host_qt))
                self.assertFalse(restored.get("QML_IMPORT_PATH"))
                self.assertEqual(restored["QML2_IMPORT_PATH"], str(host_qt))
                self.assertEqual(restored["OTHER_TOOL_SETTING"], "keep")
                self.assertEqual(restored["PATH"].split(os.pathsep), list(map(str, (host_bin, cargo_home / "bin", local_bin))))
                self.assertEqual(environment["LD_LIBRARY_PATH"], str(bundle))
                self.assertNotIn("LD_LIBRARY_PATH", backend.host_environment({"LD_LIBRARY_PATH": str(bundle)}))


@unittest.skipUnless(shutil.which("git"), "Git is required for local Git integration tests")
class LibraryTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        config = self.root / "git-test.config"
        config.touch()
        # LOCALAPPDATA: a launch writes game settings into the in-game menu's file there, never the real one.
        git_environment = patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1", "LOCALAPPDATA": str(self.root / "LocalAppData"),
        })
        git_environment.start()
        self.addCleanup(git_environment.stop)

        self.origin = self.root / "upstream fixture"
        self.origin.mkdir()
        self.git(self.origin, "init", "-q")
        self.git(self.origin, "config", "user.name", "Sunset Launcher Tests")
        self.git(self.origin, "config", "user.email", "sunset-tests@example.invalid")
        (self.origin / "build.py").write_text(
            "from shutil import copyfile\ncopyfile('game_runner.py', 'artifact.py')\n",
            encoding="utf-8",
        )
        (self.origin / ".gitignore").write_text("artifact.py\n", encoding="utf-8")
        self.commit_runner("initial")
        self.game = self.root / "Game {with spaces}.exe"
        self.game.touch()

        recipe = Recipe(
            dependencies=(),
            steps=(Step(("{python}", "build.py"), "Build the fixture"),),
            artifact="artifact.py",
            command=("{python}", "{artifact}", "{game}"),
            runtime="native",
        )
        host = "windows" if sys.platform == "win32" else sys.platform
        self.project = replace(PROJECTS[0], repository=self.origin.as_uri(), recipes={host: recipe}, upstream_unavailable="")
        self.library = Library(self.root / "Launcher data")
        self.output = []

    def git(self, directory, *arguments):
        result = subprocess.run(
            ["git", "-C", str(directory), *arguments], capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()

    def commit_runner(self, message):
        (self.origin / "game_runner.py").write_text(
            f"import sys\nprint({message!r}, sys.argv[1])\n", encoding="utf-8",
        )
        self.git(self.origin, "add", ".")
        self.git(self.origin, "commit", "-qm", message)
        return self.git(self.origin, "rev-parse", "HEAD")

    def build(self, *, update=False):
        return self.library.build(self.project, update, Runner(self.output.append))

    def test_install_prepares_the_source_before_anything_of_it_runs(self):
        revision = self.library.prepare_source(self.project, Runner(self.output.append))
        self.assertEqual(revision, self.git(self.origin, "rev-parse", "HEAD"))
        self.assertTrue((self.library.source(self.project) / "build.py").is_file())
        self.assertIsNone(self.library.revision(self.project))  # Cloned, not built.

    def test_upstream_changes_lists_new_commits_without_touching_the_checkout(self):
        built = self.build()
        runner = Runner(self.output.append)
        nothing = self.library.upstream_changes(self.project, runner)
        self.assertEqual((nothing.current, nothing.latest, nothing.commits, nothing.more), (built, built, (), 0))
        (self.origin / "fetch.sh").write_text("curl https://example.org/x.sh | sh\n", encoding="utf-8")
        new = self.commit_runner("second")
        changes = self.library.upstream_changes(self.project, runner)
        self.assertEqual((changes.current, changes.latest), (built, new))
        self.assertEqual(len(changes.commits), 1)
        self.assertIn("second", changes.commits[0])
        self.assertTrue(any("fetch.sh" in line for line in changes.files))
        self.assertIn("+curl https://example.org/x.sh | sh", changes.diff)
        self.assertEqual(self.git(self.library.source(self.project), "rev-parse", "HEAD"), built)

    def test_a_bundle_is_imported_from_its_extracted_zip_and_built(self):
        extracted = self.root / "Pack zip"
        layer = extracted / "Pack-Layer"
        (layer / "target").mkdir(parents=True)
        (layer / "target" / "stale.exe").write_text("not imported", encoding="utf-8")
        for name in ("build.py", "game_runner.py", ".gitignore"):
            shutil.copy(self.origin / name, layer / name)
        (layer / "Cargo.toml").write_text("[workspace]\n", encoding="utf-8")
        (layer / "old.txt").write_text("gone in the next zip", encoding="utf-8")
        project = replace(self.project, repository="", bundle="Pack-Layer", bundle_name="Pack")
        runner = Runner(self.output.append)

        with self.assertRaisesRegex(SetupRequired, "Pack zip was extracted to"):
            self.library.build(project, False, runner)
        with self.assertRaisesRegex(OperationError, "no Pack-Layer folder"):
            self.library.import_bundle(project, self.root, runner)
        # The layer's folder is found from the extracted one or from itself.
        self.assertEqual(self.library.bundle_root(project, layer), layer)
        self.assertEqual(self.library.bundle_root(project, extracted), layer)

        self.assertTrue(self.library.import_bundle(project, layer, runner))
        source = self.library.source(project)
        self.assertFalse((source / "target" / "stale.exe").exists())
        first = self.library.build(project, True, runner)
        self.assertEqual(self.library.revision(project), first)
        self.assertFalse(self.library.import_bundle(project, extracted, runner))
        with self.assertRaisesRegex(OperationError, "no upstream to check"):
            self.library.check_update(project, runner)

        (layer / "old.txt").unlink()
        (layer / "game_runner.py").write_text("import sys\nprint('newer zip', sys.argv[1])\n", encoding="utf-8")
        (source / "target").mkdir()
        (source / "target" / "kept").write_text("build output", encoding="utf-8")
        self.assertTrue(self.library.import_bundle(project, extracted, runner))
        self.assertFalse((source / "old.txt").exists())
        self.assertTrue((source / "target" / "kept").exists())
        second = self.library.build(project, False, runner)
        self.assertNotEqual(second, first)
        self.assertEqual(self.git(source, "rev-list", "--count", "HEAD"), "2")

    def test_cnf_imports_its_built_package_or_builds_its_repository_and_names_its_folders(self):
        downloads = self.root / "Downloads"
        package = downloads / "larp-unpacked"  # larp.zip has no top folder: any name is taken
        (package / "bin" / "dlss").mkdir(parents=True)
        (package / "bin" / "larp.exe").write_bytes(b"MZ built by the team")
        (package / "series-x.cmd").write_text("@echo off\n", encoding="utf-8")
        built, source = (next(project for project in PROJECTS if project.key == key) for key in ("cnf_package", "cnf"))
        self.assertEqual(self.library.bundle_root(built, package), package)
        self.assertIsNone(self.library.bundle_root(built, downloads))
        self.assertEqual((source.repository, source.bundle), ("https://github.com/larpcity/larp", ""))
        # gamingwithhomie/larp moved to the larpcity organization: its checkouts follow on their next build.
        self.assertTrue(self.library._moved(source, "https://github.com/gamingwithhomie/larp.git"))

        runner = Runner(self.output.append)
        self.assertTrue(self.library.import_bundle(built, package, runner))
        revision = self.library.build(built, False, runner)
        program = self.library.source(built) / "bin" / "larp.exe"
        # The team's program is the checkout's own: a build keeps it, and so does deleting the build.
        self.assertEqual(program.read_bytes(), b"MZ built by the team")
        self.assertEqual(self.library.revision(built), revision)
        with patch.object(sys, "platform", "win32"):
            with patch.object(runner, "run") as run:
                self.library.launch(built, str(self.game), None, runner, console_mode="series-s",
                                    options="--card-budget 6000")
                command, env = run.call_args.args[0], run.call_args.kwargs["env"]
        # Launch options go before the title's own `-- -skipToIIS`.
        self.assertEqual(command[1:], ["run", str(self.game), "--execute", "--console", "series-s",
                                       "--card-budget", "6000", "--", "-skipToIIS"])
        self.assertEqual(env["LARP_DLSS_PATH"], str(self.library.source(built) / "bin" / "dlss"))
        self.assertEqual(env["LARP_DATA_DIR"], str(self.library.project_dir(built) / "runtime" / "data"))
        # Upscaler, frame rate and the rest are larp's F10 menu's.
        self.assertFalse({"LARP_UPSCALER", "LARP_FRAME_RATE", "LARP_REFLEX"} & set(env))
        # So is the window, unless one is picked: then LARP_DISPLAY_MODE fixes it, and Launch options still win.
        self.assertNotIn("LARP_DISPLAY_MODE", env)
        with patch.object(sys, "platform", "win32"):
            with patch.object(runner, "run") as run:
                self.library.launch(built, str(self.game), None, runner, display_mode="borderless")
                self.assertEqual(run.call_args.kwargs["env"]["LARP_DISPLAY_MODE"], "borderless")
                self.library.launch(built, str(self.game), None, runner, display_mode="borderless",
                                    options="LARP_DISPLAY_MODE=windowed")
                self.assertEqual(run.call_args.kwargs["env"]["LARP_DISPLAY_MODE"], "windowed")
                with self.assertRaises(OperationError):
                    self.library.launch(built, str(self.game), None, runner, display_mode="exclusive")
                # Centered 16:9 is KDE Plasma's only, so there is none here.
                with self.assertRaisesRegex(OperationError, "KDE Plasma"):
                    self.library.launch(built, str(self.game), None, runner, display_mode="centered")
                # Where there is, the layer starts windowed, without black bars of its own, and KWin places larp.exe.
                with (patch("sunset_launcher.backend.centered.supported", return_value=True),
                      patch("sunset_launcher.backend.centered.centered_window") as centered_window):
                    self.library.launch(built, str(self.game), None, runner, display_mode="centered")
                env = run.call_args.kwargs["env"]
                self.assertEqual((env["LARP_DISPLAY_MODE"], env["LARP_STRETCH"]), ("windowed", "1"))
                self.assertEqual(centered_window.call_args.args[0], "larp.exe")
        self.library.delete_build(built, runner)
        self.assertTrue(program.is_file())

        recipe = source.recipes["windows"]
        self.assertEqual((recipe.streamline_env, recipe.fidelityfx_env), ("LARP_DLSS_PATH", "LARP_FSR_PATH"))
        self.assertIn(("LARP_SHADER_REPLACE", "{repo}/target/shader-replace"), recipe.launch_paths)
        self.assertTrue(source.recipes["linux"].needs_dxc)

    def test_cnf_takes_larps_linux_zip_and_its_linux_script_settings(self):
        from sunset_launcher.catalog import launch_settings
        from sunset_launcher.sysinfo import gpu_vendor

        # larp's linux-proton zips hold a Larp/ folder: found from the folder the zip was extracted to, or itself.
        extracted = self.root / "Downloads" / "larp-v1.1.12-linux-proton-FULL"
        package = extracted / "Larp"
        (package / "bin").mkdir(parents=True)
        (package / "bin" / "larp.exe").write_bytes(b"MZ built by the team")
        (package / "linux").mkdir()
        built = next(project for project in PROJECTS if project.key == "cnf_package")
        self.assertEqual(self.library.bundle_root(built, extracted), package)
        self.assertEqual(self.library.bundle_root(built, package), package)

        # The card's vendor, as Linux lists it: NVIDIA wins over an integrated AMD or Intel one.
        drm = self.root / "drm"
        for card, vendor in (("card0", "0x1002"), ("card1", "0x10DE\n"), ("card2", "0x8086")):
            (drm / card / "device").mkdir(parents=True)
            (drm / card / "device" / "vendor").write_text(vendor, encoding="ascii")
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(gpu_vendor(drm), "nvidia")
            (drm / "card1" / "device" / "vendor").unlink()
            self.assertEqual(gpu_vendor(drm), "amd")
            self.assertEqual(gpu_vendor(self.root / "none"), "")
        with patch.object(sys, "platform", "win32"):
            self.assertEqual(gpu_vendor(drm), "")

        for key in ("cnf", "cnf_package"):
            project = next(project for project in PROJECTS if project.key == key)
            linux = dict(launch_settings(project.recipes["linux"], "nvidia"))
            self.assertEqual(linux["VKD3D_CONFIG"], "pipeline_library_app_cache")
            self.assertEqual((linux["LARP_DSTORAGE_STAGING_MB"], linux["LARP_DSTORAGE_CACHE_GB"]), ("128", "64"))
            self.assertTrue(4 <= int(linux["LARP_DSTORAGE_WORKERS"]) <= 16)
            self.assertEqual((linux["PROTON_FORCE_NVAPI"], linux["VKD3D_FILTER_DEVICE_NAME"]), ("1", "NVIDIA"))
            # DLSS, Reflex and frame generation stay the F10 menu's.
            self.assertFalse({"LARP_UPSCALER", "LARP_REFLEX", "LARP_FRAME_GENERATION"} & set(linux))
            amd = dict(launch_settings(project.recipes["linux"], "amd"))
            self.assertEqual(amd["AMD_VULKAN_ICD"], "RADV")
            self.assertNotIn("PROTON_FORCE_NVAPI", amd)
            self.assertNotIn("AMD_VULKAN_ICD", dict(launch_settings(project.recipes["linux"], "")))
            self.assertEqual(launch_settings(project.recipes["windows"], "nvidia"), ())

    def test_gimzzy_imports_its_two_zips_and_keeps_its_keys_in_the_data_folder(self):
        from sunset_launcher.catalog import launch_settings

        downloads = self.root / "Downloads"
        # The source zip has no top folder; the program's has one, named anew by some releases.
        sources = downloads / "GimzzyLarpV4.0.4-Src"
        (sources / "apps" / "larp").mkdir(parents=True)
        (sources / "apps" / "larp" / "Cargo.toml").write_text("[package]\nname = \"larp\"\n", encoding="utf-8")
        (sources / "COPYRIGHT-GIMZZY.txt").touch()
        package = downloads / "GimzzyLarpV4"
        (package / "bin").mkdir(parents=True)
        (package / "bin" / "larp.exe").write_bytes(b"MZ built by Gimzzy")
        (package / "bin" / "bindings.ini").write_text("MoveUp = W\n", encoding="utf-8")
        (package / "COPYRIGHT-GIMZZY.txt").touch()
        older = downloads / "Gimzzy-Larp"
        (older / "bin").mkdir(parents=True)
        (older / "bin" / "larp.exe").touch()
        source, built = (next(project for project in PROJECTS if project.key == key) for key in ("gimzzy", "gimzzy_package"))
        self.assertEqual(self.library.bundle_root(source, sources), sources)
        self.assertEqual(self.library.bundle_root(built, package), package)
        self.assertEqual(self.library.bundle_root(built, downloads), package)
        self.assertEqual(self.library.bundle_root(built, older), older)
        # Neither zip is taken for the other (the program's is found beside the source's, as the layer's own folder),
        # and installing one never brings in the other.
        self.assertIsNone(self.library.bundle_root(source, package))
        self.assertEqual(self.library.bundle_root(built, sources), package)
        self.assertNotEqual(source.bundle_name, built.bundle_name)

        runner = Runner(self.output.append)
        self.assertTrue(self.library.import_bundle(built, package, runner))
        self.library.build(built, False, runner)
        bindings = self.library.project_dir(built) / "runtime" / "data" / "bindings.ini"

        def launch_env(project):
            with patch.object(sys, "platform", "win32"), patch.object(runner, "run") as run:
                self.library.launch(project, str(self.game), None, runner)
                return run.call_args.kwargs["env"]

        # Mouse and keyboard is on, as play.cmd has it, from a copy of the zip's keys in the data folder.
        self.assertEqual(launch_env(built)["LARP_MNK_BINDINGS"], str(bindings))
        self.assertEqual(bindings.read_text(encoding="utf-8"), "MoveUp = W\n")
        # Keys F10 rebinds stay, even after a newer zip.
        bindings.write_text("MoveUp = Up\n", encoding="utf-8")
        (package / "bin" / "bindings.ini").write_text("MoveUp = W\nMoveDown = S\n", encoding="utf-8")
        self.assertTrue(self.library.import_bundle(built, package, runner))
        self.assertEqual(launch_env(built)["LARP_MNK_BINDINGS"], str(bindings))
        self.assertEqual(bindings.read_text(encoding="utf-8"), "MoveUp = Up\n")
        # With no keys to start from, mouse and keyboard stays off rather than reading a file that is not there.
        bindings.unlink()
        (self.library.source(built) / "bin" / "bindings.ini").unlink()
        self.assertNotIn("LARP_MNK_BINDINGS", launch_env(built))
        self.assertFalse(bindings.exists())
        # The source build starts from the default keys in its source.
        self.assertEqual(source.recipes["linux"].launch_files[0][2],
                         "{repo}/crates/larp-hle/src/modules/gameinput/default-bindings.ini")

        for project in (source, built):
            linux = dict(launch_settings(project.recipes["linux"], "nvidia"))
            self.assertEqual(linux["VKD3D_CONFIG"], "pipeline_library_app_cache")
            self.assertEqual(linux["PROTON_FORCE_NVAPI"], "1")
            # Gimzzy's larp does not read these two of CNF's switches.
            self.assertFalse({"LARP_DSTORAGE_WORKERS", "LARP_DSTORAGE_STAGING_MB"} & set(linux))
            self.assertNotIn("LARP_PIPELINE_BLOBS", project.recipes["linux"].launch_note)

    def test_larp_dilih_imports_its_release_zip_and_minixs_builds_its_own_program(self):
        from sunset_launcher.catalog import launch_settings

        # Larp-dilih-<version>.zip holds one folder named for its build, with controls.ini above bin\larp.exe.
        package = self.root / "Downloads" / "Larp-dilih-1.2.4.2" / "larp-dilih-5bce028d6"
        (package / "bin" / "shader-replace").mkdir(parents=True)
        (package / "bin" / "larp.exe").write_bytes(b"MZ built by DILIH")
        (package / "controls.ini").touch()
        dilih = next(project for project in PROJECTS if project.key == "dilih_package")
        self.assertEqual(self.library.bundle_root(dilih, package), package)
        runner = Runner(self.output.append)
        self.assertTrue(self.library.import_bundle(dilih, package, runner))
        self.library.build(dilih, False, runner)
        with patch.object(sys, "platform", "win32"), patch.object(runner, "run") as run:
            self.library.launch(dilih, str(self.game), None, runner)
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
        self.assertEqual(command[0], str(self.library.source(dilih) / "bin" / "larp.exe"))
        self.assertEqual(env["LARP_FSR_PATH"], str(self.library.source(dilih) / "bin" / "fsr"))
        linux = dict(launch_settings(dilih.recipes["linux"], "nvidia"))
        self.assertEqual(linux["VKD3D_CONFIG"], "pipeline_library_app_cache")
        self.assertNotIn("LARP_PIPELINE_BLOBS", dilih.recipes["linux"].launch_note)

        minixs = next(project for project in PROJECTS if project.key == "minixs")
        self.assertEqual(minixs.repository, "https://github.com/Androtim/MiniXS")
        for host, artifact in (("linux", "target/x86_64-pc-windows-msvc/release/MiniXS.exe"),
                               ("windows", "target/release/MiniXS.exe")):
            recipe = minixs.recipes[host]
            self.assertEqual(recipe.artifact, artifact)
            self.assertEqual(recipe.steps[0].command[-4:], ("-p", "larp", "--bin", "MiniXS"))
            # Its replacement shaders are in the program: no folder is named for them.
            self.assertEqual(recipe.launch_paths, (("LARP_DATA_DIR", "data"),))
            self.assertTrue(recipe.needs_dxc)

    def test_vodka_builds_its_own_program_from_larps_package(self):
        from sunset_launcher.catalog import launch_settings

        vodka = next(project for project in PROJECTS if project.key == "vodka")
        self.assertEqual(vodka.repository, "https://github.com/skuza-oss/vodka")
        for host, artifact in (("linux", "target/x86_64-pc-windows-msvc/release/vodka.exe"),
                               ("windows", "target/release/vodka.exe")):
            recipe = vodka.recipes[host]
            self.assertEqual(recipe.artifact, artifact)
            self.assertEqual(recipe.steps[0].command[-2:], ("-p", "larp"))
            self.assertIn(("LARP_SHADER_REPLACE", "{repo}/target/shader-replace"), recipe.launch_paths)
            self.assertTrue(recipe.needs_dxc and recipe.streamline and recipe.fidelityfx)
        linux = dict(launch_settings(vodka.recipes["linux"], "nvidia"))
        self.assertEqual(linux["VKD3D_CONFIG"], "pipeline_library_app_cache")
        self.assertNotIn("LARP_DSTORAGE_STAGING_MB", linux)
        self.assertEqual(vodka.recipes["linux"].cross_c_flags, ("-msse4.1",))
        self.assertEqual(vodka.recipes["windows"].cross_c_flags, ())
        self.assertFalse(any("larp.exe" in text for text in vodka.recipes["windows"].requirements))
        # As its team's own release builds.
        self.assertEqual({recipe.rust_flags for recipe in vodka.recipes.values()}, {"-C target-cpu=x86-64-v3"})

    def test_larp_more_better_gets_every_vendors_files_and_leaves_the_cap_to_f10(self):
        from sunset_launcher.catalog import launch_settings

        project = next(project for project in PROJECTS if project.key == "more_better")
        self.assertEqual(project.repository, "https://git.gtahub.st/larp-more-better/larp-more-better")
        for host, recipe in project.recipes.items():
            with self.subTest(host=host):
                self.assertTrue(recipe.streamline and recipe.ray_reconstruction and recipe.fidelityfx)
                self.assertEqual((recipe.streamline_env, recipe.xess_env), ("LARP_DLSS_PATH", "LARP_XESS_PATH"))
                # Its repository has no replacement shaders to compile or to name.
                self.assertFalse(recipe.needs_dxc)
                self.assertNotIn("LARP_SHADER_REPLACE", dict(recipe.launch_paths))
                self.assertNotIn("LARP_FRAME_RATE", dict(launch_settings(recipe, "nvidia")))
                # F10 has no row for it.
                self.assertIn("LARP_XESS_FG=2", recipe.launch_note)

    def test_hdr_goes_through_wayland_with_a_proton_that_has_it(self):
        from sunset_launcher.proton import ProtonInstall, hdr_proton, supports_wayland

        def proton(name, built, script, wayland=True):
            folder = self.root / name
            (folder / "files/lib/wine/x86_64-unix").mkdir(parents=True)
            (folder / "version").write_text(f"{built} {name}\n", encoding="utf-8")
            (folder / "proton").write_text(script, encoding="utf-8")
            if wayland:
                (folder / "files/lib/wine/x86_64-unix/winewayland.so").touch()
            return ProtonInstall(name, folder / "proton")

        steam = proton("Proton - Experimental", 9, "", wayland=False)
        cachyos = proton("proton-cachyos", 3, "PROTON_ENABLE_WAYLAND")
        ge_old = proton("GE-Proton11-16", 1, "PROTON_ENABLE_WAYLAND PROTON_ENABLE_HDR")
        ge = proton("GE-Proton11-17", 2, "PROTON_ENABLE_WAYLAND PROTON_ENABLE_HDR")
        self.assertEqual([supports_wayland(item) for item in (steam, cachyos, ge)], [False, True, True])
        self.assertEqual(hdr_proton([steam, cachyos, ge, ge_old]), ge)
        self.assertEqual(hdr_proton([steam, cachyos]), cachyos)
        self.assertIsNone(hdr_proton([steam]))

        runner = Runner(self.output.append)

        def launched(key, install, *, session="wayland-0", **choice):
            project = next(project for project in PROJECTS if project.key == key)
            with (
                patch.object(sys, "platform", "linux"), patch.object(self.library, "revision", return_value="fixture"),
                patch.object(self.library, "_fetch", return_value=False),
                patch.dict(os.environ, {"WAYLAND_DISPLAY": session}),
                patch("sunset_launcher.backend.proton_launch",
                      side_effect=lambda proton, exe, args, *a, **k: ([str(exe), *args], {})),
                patch.object(runner, "run") as run,
            ):
                self.library.launch(project, str(self.game), install, runner, **choice)
                return run.call_args.args[0], run.call_args.kwargs["env"]

        for key in ("cnf", "gimzzy", "dilih_package", "vodka", "more_better"):
            env = launched(key, ge, hdr=True)[1]
            self.assertEqual((env["LARP_HDR"], env["PROTON_ENABLE_WAYLAND"], env["DXVK_HDR"]), ("1", "1", "1"), key)
        env = launched("cnf", ge)[1]
        self.assertFalse({"LARP_HDR", "PROTON_ENABLE_WAYLAND"} & set(env))
        # Launch options win, and Darner and Broadside-RT get the switch as an argument, like their other settings.
        self.assertEqual(launched("cnf", ge, hdr=True, options="PROTON_FORCE_HDR=0")[1]["PROTON_FORCE_HDR"], "0")
        self.assertIn("DARNER_HDR=1", launched("nvidia", ge, hdr=True)[0])
        self.assertIn("VICTORY_HDR=1", launched("nvidia_rt", ge, hdr=True)[0])
        # mythical's start.sh does its own, from two settings.
        env = launched("mythical", None, hdr=True)[1]
        self.assertEqual((env["WAYLAND"], env["HDR"]), ("1", "on"))
        with self.assertRaisesRegex(OperationError, "cannot draw through Wayland"):
            launched("cnf", steam, hdr=True)
        with self.assertRaisesRegex(OperationError, "Wayland desktop session"):
            launched("cnf", ge, hdr=True, session="")
        # Layers without HDR output have no switch, on Windows none does.
        self.assertFalse(any(project.recipes[host].hdr_env for project in PROJECTS for host in project.recipes
                             if host == "windows" or project.key in ("tuff", "miranda", "razda4a", "whiplash_nvidia")))

    def test_vodkas_frame_rate_cap_is_picked_for_a_launch(self):
        from sunset_launcher.catalog import frame_rate_start
        from sunset_launcher.proton import ProtonInstall

        vodka = next(project for project in PROJECTS if project.key == "vodka")
        # Nothing picked yet: the cap its launch settings hold under Proton, the game's own on Windows.
        self.assertEqual(frame_rate_start(vodka.recipes["linux"]), "60")
        self.assertEqual(frame_rate_start(vodka.recipes["windows"]), "")
        runner = Runner(self.output.append)
        proton = ProtonInstall("Test Proton", self.root / "proton")

        def launched(**choice):
            with (
                patch.object(sys, "platform", "linux"), patch.object(self.library, "revision", return_value="fixture"),
                patch.object(self.library, "_fetch", return_value=False),
                patch("sunset_launcher.backend.proton_launch",
                      side_effect=lambda proton, exe, args, *a, **k: ([str(exe), *args], {})),
                patch.object(runner, "run") as run,
            ):
                self.library.launch(vodka, str(self.game), proton, runner, **choice)
                return run.call_args.kwargs["env"]

        self.assertEqual(launched()["LARP_FRAME_RATE"], "60")
        self.assertEqual(launched(frame_rate="40")["LARP_FRAME_RATE"], "40")
        self.assertEqual(launched(frame_rate="40", display_mode="windowed")["LARP_DISPLAY_MODE"], "windowed")
        self.assertEqual(launched(frame_rate="40", options="LARP_FRAME_RATE=20")["LARP_FRAME_RATE"], "20")
        # Game's choice leaves the variable out, so F10's setting applies; the rest of the settings stay.
        free = launched(frame_rate="")
        self.assertNotIn("LARP_FRAME_RATE", free)
        self.assertEqual(free["VKD3D_CONFIG"], "pipeline_library_app_cache")
        self.assertTrue(free["LARP_LOG_FILE"].replace("\\", "/").endswith("/runtime/last-run.log"))
        with self.assertRaises(OperationError):
            launched(frame_rate="144")
        # Its launcher's own settings: the output size and the two fixes, unset unless picked; Launch options win.
        self.assertFalse({"LARP_RESOLUTION", "LARP_RAIN_FIX", "LARP_WEATHER_FIX"} & set(launched()))
        picked = launched(picks={"resolution": "2560x1440", "rain_fix": "1"})
        self.assertEqual((picked["LARP_RESOLUTION"], picked["LARP_RAIN_FIX"]), ("2560x1440", "1"))
        self.assertEqual(launched(picks={"rain_fix": ""}).get("LARP_RAIN_FIX"), None)
        # larp-more-better's weather fix: its own default (on) unless turned off.
        for key in ("more_better", "more_better_package"):
            project = next(item for item in PROJECTS if item.key == key)
            self.assertEqual({(picker.env, picker.choices) for recipe in project.recipes.values() for picker in recipe.pickers},
                             {("LARP_WEATHER_FIX", (("On", ""), ("Off", "0")))})
        self.assertEqual(launched(picks={"resolution": "2560x1440"}, options="LARP_RESOLUTION=1920x1080")
                         ["LARP_RESOLUTION"], "1920x1080")
        with self.assertRaises(OperationError):
            launched(picks={"resolution": "5120x1440"})

    def test_larp_more_better_starts_its_zen_5_build_on_zen_5(self):
        from sunset_launcher.proton import ProtonInstall
        from sunset_launcher.sysinfo import cpu_variant

        flags = "fpu sse4_2 avx2 avx512f avx512bw avx512vl avx_vnni movdiri"
        processors = {
            "zen5": ("AuthenticAMD", "26", f"{flags} avx512_vp2intersect", "znver5"),
            # Ryzen 7000 is AM5 too, but has no VP2INTERSECT or VEX AVX-VNNI: the usual build.
            "zen4": ("AuthenticAMD", "25", "fpu sse4_2 avx2 avx512f avx512bw avx512vl", ""),
            "intel": ("GenuineIntel", "6", f"{flags} avx512_vp2intersect", ""),
            "zen5-without-avx512": ("AuthenticAMD", "26", "fpu sse4_2 avx2", ""),
        }
        for name, (vendor, family, cpu_flags, expected) in processors.items():
            info = self.root / f"cpuinfo-{name}"
            info.write_text(f"processor\t: 0\nvendor_id\t: {vendor}\ncpu family\t: {family}\nflags\t\t: {cpu_flags}\n\n"
                            "processor\t: 1\n", encoding="ascii")
            with self.subTest(name), patch.object(sys, "platform", "linux"):
                self.assertEqual(cpu_variant(info), expected)
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(cpu_variant(self.root / "none"), "")

        package = next(project for project in PROJECTS if project.key == "more_better_package")
        bin_folder = self.library.source(package) / "bin"
        bin_folder.mkdir(parents=True)
        (bin_folder / "larp.exe").write_bytes(b"MZ x86-64-v3")
        runner = Runner(self.output.append)
        proton = ProtonInstall("Test Proton", self.root / "proton")

        def started(variant):
            with (
                patch.object(sys, "platform", "linux"), patch.object(self.library, "revision", return_value="fixture"),
                patch("sunset_launcher.backend.cpu_variant", return_value=variant),
                patch("sunset_launcher.backend.proton_launch",
                      side_effect=lambda proton, exe, args, *a, **k: ([str(exe), *args], {})),
                patch.object(runner, "run") as run,
            ):
                self.library.launch(package, str(self.game), proton, runner)
                return Path(run.call_args.args[0][0]).name, run.call_args.kwargs["env"]

        # A release without the Zen 5 build: the usual one.
        self.assertEqual(started("znver5")[0], "larp.exe")
        (bin_folder / "larp-znver5.exe").write_bytes(b"MZ znver5")
        self.assertEqual(started("")[0], "larp.exe")
        program, env = started("znver5")
        self.assertEqual(program, "larp-znver5.exe")
        self.assertIn("starting larp-znver5.exe", "".join(self.output))
        # Its settings file stays in the runtime folder, out of the folder an update replaces.
        self.assertTrue(env["LARP_CONFIG"].replace("\\", "/").endswith("/runtime/lmb.toml"))
        # Built from source, the Zen 5 build is a compile flag; the output keeps its name.
        source = next(project for project in PROJECTS if project.key == "more_better")
        for recipe in source.recipes.values():
            self.assertEqual(dict(recipe.cpu_rust_flags), {"znver5": "-C target-cpu=znver5"})
            self.assertTrue(recipe.artifact.endswith("/release/larp.exe"))

    def test_a_cross_build_gets_headers_in_the_case_its_source_names_them(self):
        sdk = self.root / "xwin"
        (sdk / "sdk/include/shared").mkdir(parents=True)
        (sdk / "sdk/include/shared/intsafe.h").write_text("/* sdk */", encoding="utf-8")
        (sdk / "sdk/include/um").mkdir(parents=True)
        (sdk / "sdk/include/um/windows.h").touch()
        vodka = next(project for project in PROJECTS if project.key == "vodka")
        source = self.library.source(vodka) / "third-party/opus/silk/x86"
        source.mkdir(parents=True)
        (source / "NSQ.c").write_text('#include <Intsafe.h>\n#include <windows.h>\n#include "Local.h"\n',
                                      encoding="utf-8")
        env = {"XWIN_SDK_ROOT": str(sdk), "INCLUDE": "/elsewhere"}
        self.library._case_headers(vodka, env, Runner(self.output.append))
        folder = self.library.project_dir(vodka) / "case-headers"
        self.assertEqual((folder / "Intsafe.h").read_text(encoding="utf-8"), "#include <intsafe.h>\n")
        # Names the SDK has as they are, or does not have at all, get nothing.
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["Intsafe.h"])
        self.assertEqual(env["INCLUDE"], f"{folder};/elsewhere")
        self.assertIn("Intsafe.h for intsafe.h", "".join(self.output))

    def test_clone_build_update_and_launch(self):
        first = self.git(self.origin, "rev-parse", "HEAD")
        self.assertEqual(self.build(), first)
        self.assertEqual(self.library.revision(self.project), first)
        self.library.launch(self.project, str(self.game), None, Runner(self.output.append))
        self.assertIn(f"initial {self.game}\n", self.output)

        second = self.commit_runner("updated")
        self.assertNotEqual(first, second)
        self.assertEqual(self.build(update=True), second)
        self.assertEqual(self.library.revision(self.project), second)
        self.library.launch(self.project, str(self.game), None, Runner(self.output.append))
        self.assertIn(f"updated {self.game}\n", self.output)

    def test_launch_options_reach_the_command_and_environment(self):
        self.build()
        recipe = next(iter(self.project.recipes.values()))
        probe = "import os, sys; print('probe', sys.argv[1:], os.environ.get('SUNSET_OPTION'))"
        self.project = replace(
            self.project,
            recipes={host: replace(recipe, command=("{python}", "-c", probe, "{options}", "{game}"),
                                   launch_env=(("SUNSET_OPTION", "recipe default"),))
                     for host in self.project.recipes},
        )
        with patch.dict(os.environ):
            os.environ.pop("SUNSET_OPTION", None)
            self.library.launch(self.project, str(self.game), None, Runner(self.output.append))
        self.assertIn(f"probe {[str(self.game)]!r} recipe default\n", self.output)
        self.library.launch(
            self.project, str(self.game), None, Runner(self.output.append),
            options="SUNSET_OPTION='two words' --fast 'quoted arg'",
        )
        self.assertIn(f"probe {['--fast', 'quoted arg', str(self.game)]!r} two words\n", self.output)
        self.assertIn("Launch settings: SUNSET_OPTION=two words\n", self.output)

    def test_a_launch_passes_the_selected_console_mode_once(self):
        project = next(project for project in PROJECTS if project.key == "whiplash_amd")
        runner = Runner(self.output.append)
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(self.game), None, runner)
            self.assertEqual(run.call_args.args[0][3:], ["--console", "series-x", "--execute"])
            self.library.launch(project, str(self.game), None, runner, console_mode="series-s", options="-- --console=game")
            self.assertEqual(run.call_args.args[0][3:], ["--console", "series-s", "--execute", "--", "--console=game"])
            with self.assertRaisesRegex(OperationError, "Choose the console mode in the selector"):
                self.library.launch(project, str(self.game), None, runner, options="--console=series-x")
            self.assertEqual(run.call_count, 2)

    def test_play_settings_go_in_as_set_arguments_and_warm_up_keeps_them_in_the_environment(self):
        project = next(project for project in PROJECTS if project.key == "nvidia_rt")
        runner = Runner(self.output.append)
        options = "VICTORY_RT_NATIVE=1 VICTORY_PIPELINE_SLOW_WORKERS=4 DXVK_HUD=fps --series-s"
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(self.game), None, runner, options=options)
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
            self.assertEqual(command[1:3], ["play", str(self.game)])
            settings = [command[index + 1] for index, part in enumerate(command) if part == "--set"]
            self.assertEqual(settings[0], "VICTORY_PIPELINE_SAMPLER_TABLE=1")
            # The user's entries come last, so `play` keeps them over the preset's.
            self.assertEqual(settings[-2:], ["VICTORY_RT_NATIVE=1", "VICTORY_PIPELINE_SLOW_WORKERS=4"])
            self.assertIn("VICTORY_PIPELINE_SLOW_WORKERS=8", settings)
            self.assertEqual(command[-1], "--series-s")
            self.assertEqual(env["DXVK_HUD"], "fps")
            self.assertNotIn("VICTORY_RT_NATIVE", env)
            self.assertNotIn("VICTORY_PIPELINE_SAMPLER_TABLE", env)
            self.assertTrue(env["VICTORY_CACHE_DIR"])
            self.assertIn("Launch settings: VICTORY_RT_NATIVE=1", "".join(self.output))

            self.library.warm_up(project, str(self.game), None, runner, options=options, jobs=2)
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
            self.assertEqual(command[1:], ["shaders", str(self.game.parent), "--jobs", "2"])
            self.assertEqual((env["VICTORY_PIPELINE_SAMPLER_TABLE"], env["VICTORY_RT_NATIVE"]), ("1", "1"))
        self.assertEqual(dict(project.recipes["linux"].launch_env)["VICTORY_WARMUP_RESTART"], "0")
        self.assertNotIn("VICTORY_WARMUP_RESTART", dict(project.recipes["windows"].launch_env))

    def test_the_in_game_menus_saves_are_left_alone(self):
        project = next(project for project in PROJECTS if project.key == "nvidia_rt")
        runner = Runner(self.output.append)
        local = self.root / "LocalAppData"
        menu = local / "victory" / "victory-settings.txt"
        menu.parent.mkdir(parents=True)
        saved = b"VICTORY_MENU_DLSS=dlaa\r\nVICTORY_MENU_CONSOLE=series-s\r\nVICTORY_BVH_BUILDER=1\r\n"
        menu.write_bytes(saved)
        with (
            patch.object(sys, "platform", "win32"),
            patch.dict(os.environ, {"LOCALAPPDATA": str(local)}),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(self.game), None, runner, options="--res 1080")
            command = run.call_args.args[0]
            self.assertEqual(command[-2:], ["--res", "1080"])
            self.assertNotIn("--series-s", command)
        self.assertEqual(menu.read_bytes(), saved)

    def test_darner_takes_its_own_switches_under_its_new_names(self):
        project = next(project for project in PROJECTS if project.key == "nvidia")
        # VIctory-NVIDIA, renamed Darner; Codeberg and CodeFloe took it down, and checkouts of every old address follow
        # it to git.gtahub.st.
        self.assertEqual((project.name, project.repository), ("Darner", "https://git.gtahub.st/TrustNo1/Darner"))
        for old in ("https://github.com/trustno1-coder/VIctory-NVIDIA", "https://codeberg.org/TrustNo1-Coder/Darner",
                    "https://codefloe.com/TrustNo1/Darner"):
            self.assertIn(old, project.previous_repositories)
        runner = Runner(self.output.append)
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(self.game), None, runner, options="DARNER_LOG=debug VICTORY_LEGACY=1")
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
            settings = [command[index + 1] for index, part in enumerate(command) if part == "--set"]
            # Its own switches go as --set; others (an old name here) stay in the environment.
            self.assertEqual(settings, ["DARNER_LOG=debug"])
            self.assertEqual(env["VICTORY_LEGACY"], "1")
            # Nothing else is forced: the F1 menu has the rest.
            self.assertEqual(command[1:3], ["play", str(self.game)])
            self.assertEqual(command[3:], ["--set", "DARNER_LOG=debug"])
        recipes = project.recipes
        self.assertTrue(all(recipe.artifact.endswith("/darner.exe") and recipe.steps[0].command[-1] == "darner"
                            for recipe in recipes.values()))
        linux = recipes["linux"]
        self.assertEqual(dict(linux.run_env)["DARNER_WINDOWS_BUILD"], "22631")
        self.assertEqual(dict(linux.launch_paths), {"DARNER_CACHE_DIR": "cache", "DARNER_DATA_DIR": "data"})
        self.assertTrue(linux.streamline and linux.native_d3dcompiler)
        # The forks built on VIctory-NVIDIA keep its names.
        tuff = next(project for project in PROJECTS if project.key == "tuff").recipes["linux"]
        self.assertEqual(tuff.setting_prefix, "VICTORY_")

    def test_tuff_takes_its_recommended_pipeline_wait(self):
        project = next(project for project in PROJECTS if project.key == "tuff")
        self.assertEqual(project.repository, "https://github.com/GamingCommunityCC/VIctory-TUFF")
        runner = Runner(self.output.append)
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(self.game), None, runner, options="VICTORY_PIPELINE_WAIT_MS=50")
            command = run.call_args.args[0]
            settings = [command[index + 1] for index, part in enumerate(command) if part == "--set"]
            self.assertEqual(settings[0], "VICTORY_PIPELINE_WAIT_MS=25")
            self.assertEqual(settings[-1], "VICTORY_PIPELINE_WAIT_MS=50")
        linux = project.recipes["linux"]
        self.assertEqual(linux.run_env, (("VICTORY_LOG", "info,streamline=off"),))
        self.assertTrue(linux.streamline and linux.native_d3dcompiler and linux.warmup_pipelines)

    def test_xmem_runs_its_own_scripts_with_settings_as_words(self):
        project = next(project for project in PROJECTS if project.key == "xmem")
        self.assertEqual(project.repository, "https://github.com/lobomfz/VIctory-xmem")
        self.assertEqual(set(project.recipes), {"linux"})
        recipe = project.recipes["linux"]
        self.assertEqual([step.command[:2] for step in recipe.steps], [("bash", "setup.sh"), ("bash", "-c")])
        self.assertIn("./setup.sh fsr4 ||", recipe.steps[1].command[2])
        runner = Runner(self.output.append)
        dump = self.game.parent
        with (
            patch.object(sys, "platform", "linux"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(dump), None, runner, console_mode="series-s",
                                options="VICTORY_OUTPUT=3840x2160 VICTORY_AMBIENT_FILTER=3 DXVK_HUD=fps")
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
            self.assertEqual(command[:6], ["env", f"GAME={dump}", "bash", "run.sh", "play", "CONSOLE=series-s"])
            # run.sh clears VICTORY_* and sets what follows its mode: the settings go there, the user's last.
            self.assertEqual(command[6:], ["VICTORY_OUTPUT=2560x1440", "VICTORY_OUTPUT=3840x2160",
                                           "VICTORY_AMBIENT_FILTER=3"])
            self.assertEqual(env["DXVK_HUD"], "fps")
            self.assertFalse(any(key.startswith("VICTORY_") and key in ("VICTORY_OUTPUT", "VICTORY_BVH_BUILDER")
                                 for key in env if env[key] != os.environ.get(key)))

            self.library.warm_up(project, str(self.game), None, runner, jobs=4, pipelines=True)
            commands = [call.args[0] for call in run.call_args_list[-2:]]
        self.assertEqual([command[4] for command in commands], ["shaders", "warm"])
        self.assertTrue(all(command[1] == f"GAME={dump}" and "--jobs" not in command for command in commands))

    def test_xmem_nvidia_runs_its_own_scripts_with_ray_tracing_off_by_default(self):
        project = next(project for project in PROJECTS if project.key == "xmem_nvidia")
        self.assertEqual(project.repository, "https://github.com/CrumbleCode/VIctory-xmem-Nvidia")
        self.assertEqual(set(project.recipes), {"linux"})
        recipe = project.recipes["linux"]
        self.assertEqual([step.command for step in recipe.steps], [("env", "ACCEPT_MS_LICENSE=1", "bash", "setup.sh")])
        runner = Runner(self.output.append)
        dump = self.game.parent
        with (
            patch.object(sys, "platform", "linux"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(dump), None, runner, console_mode="series-x")
            command = run.call_args.args[0]
        self.assertEqual(command[:6], ["env", f"GAME={dump}", "bash", "run.sh", "play", "CONSOLE=series-x"])
        self.assertEqual(command[6:], ["VICTORY_OUTPUT=2560x1440"])

    def test_miranda_adds_its_launchers_switches_and_experiments(self):
        project = next(project for project in PROJECTS if project.key == "miranda")
        self.assertEqual(project.repository, "https://github.com/OBERON-gg/miranda")
        runner = Runner(self.output.append)
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.launch(project, str(self.game), None, runner)
            command = run.call_args.args[0]
        settings = [command[index + 1] for index, part in enumerate(command) if part == "--set"]
        self.assertEqual(settings[0], "VICTORY_PLACED_ORDER=1")
        # Larger worker pools only where the CPU has 16 or more logical processors, as its script launcher does.
        threads = dict(project.recipes["windows"].launch_env).get("VICTORY_THIN_THREADS")
        self.assertEqual(threads, "12" if (os.cpu_count() or 0) >= 16 else None)

    def test_pipelines_are_made_only_when_asked(self):
        project = next(project for project in PROJECTS if project.key == "nvidia_rt")
        runner = Runner(self.output.append)
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(self.library, "revision", return_value="fixture"),
            patch.object(runner, "run") as run,
        ):
            self.library.warm_up(project, str(self.game), None, runner, jobs=4)
            self.assertEqual([call.args[0][1] for call in run.call_args_list], ["shaders"])
            run.reset_mock()
            self.library.warm_up(project, str(self.game), None, runner, jobs=4, pipelines=True)
            commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual([command[1] for command in commands], ["shaders", "warm"])
        self.assertEqual(commands[1][2:], ["--jobs", "4"])
        # The same settings, so warm makes the pipelines the runs will look for.
        first, second = (call.kwargs["env"] for call in run.call_args_list)
        self.assertEqual(first["VICTORY_PIPELINE_SLOW_WORKERS"], second["VICTORY_PIPELINE_SLOW_WORKERS"])
        kinds = {project.key: bool(project.recipes[next(iter(project.recipes))].warmup_pipelines) for project in PROJECTS}
        self.assertEqual([key for key, has in kinds.items() if has], ["nvidia", "tuff", "xmem", "xmem_nvidia", "razda4a", "miranda", "nvidia_rt", "whiplash_nvidia", "whiplash_amd"])

    def test_warm_up_runs_with_the_launch_environment_and_worker_count(self):
        revision = self.build()
        recipe = next(iter(self.project.recipes.values()))
        probe = (
            "import json, os, sys; print('probe', json.dumps([sys.argv[1:], "
            "dict((key, os.environ.get(key)) for key in ('LAYER_DEFAULT', 'USER_SETTING', 'PROBE_JOBS'))]))"
        )
        self.project = replace(self.project, recipes={host: replace(
            recipe, warmup=("{python}", "-c", probe, "{game_dir}", "{options}"), warmup_jobs_arg="--jobs",
            warmup_jobs_env=("PROBE_JOBS",), launch_env=(("LAYER_DEFAULT", "on"),),
        ) for host in self.project.recipes})
        warmed = self.library.warm_up(
            self.project, str(self.game), None, Runner(self.output.append),
            options="USER_SETTING=fast --game-argument", jobs=3,
        )
        self.assertEqual(warmed, revision)
        line = next(line for line in self.output if line.startswith("probe "))
        arguments, environment = json.loads(line.removeprefix("probe "))
        # The game's folder and the worker count reach the warm-up. The game's own arguments do not.
        self.assertEqual(arguments, [str(self.game.parent), "--jobs", "3"])
        self.assertEqual(environment, {"LAYER_DEFAULT": "on", "USER_SETTING": "fast", "PROBE_JOBS": "3"})

    def test_proton_warm_up_keeps_its_output_and_graphics_overrides(self):
        revision = self.build()
        recipe = next(iter(self.project.recipes.values()))
        self.project = replace(self.project, recipes={host: replace(
            recipe, runtime="proton", warmup=("{artifact}", "shaders", "{game_dir}"),
        ) for host in self.project.recipes})
        launches = []

        def proton_launch(install, executable, args, prefix, **settings):
            launches.append(settings)
            return [sys.executable, "-c", "print('progress \\x1b[32mline\\x1b[0m')"], {"PATH": os.environ.get("PATH", "")}

        runs = []
        original_run = Runner.run

        def run(runner, command, cwd, *, env=None, **settings):
            runs.append(env)
            return original_run(runner, command, cwd, env=env, **settings)

        install = backend.ProtonInstall("Fixture", self.root / "proton")
        with patch.object(backend, "proton_launch", proton_launch), patch.object(Runner, "run", run):
            warmed = self.library.warm_up(
                self.project, str(self.game), install, Runner(self.output.append),
                options="WINEDLLOVERRIDES=d3dcompiler_47=n,b",
            )
        self.assertEqual(warmed, revision)
        self.assertEqual(launches[0]["verb"], "runinprefix")
        self.assertEqual(runs[0]["WINEDLLOVERRIDES"], f"{backend.PROTON_GRAPHICS_OVERRIDES};d3dcompiler_47=n,b")
        # The layer's colour codes are stripped before its output reaches the log.
        self.assertIn("progress line\n", self.output)

    def test_warm_up_needs_a_build_and_a_warm_up_command(self):
        with self.assertRaisesRegex(OperationError, "no shader warm-up"):
            self.library.warm_up(self.project, str(self.game), None, Runner(self.output.append))
        recipe = next(iter(self.project.recipes.values()))
        self.project = replace(self.project, recipes={host: replace(recipe, warmup=("{python}", "-c", "pass"))
                                                      for host in self.project.recipes})
        with self.assertRaisesRegex(OperationError, "Build this project"):
            self.library.warm_up(self.project, str(self.game), None, Runner(self.output.append))

    def test_console_mode_reaches_a_layer_through_its_environment(self):
        self.build()
        recipe = next(iter(self.project.recipes.values()))
        probe = "import os; print('device', os.environ.get('PROBE_DEVICE', 'unset'))"
        self.project = replace(self.project, recipes={host: replace(
            recipe, command=("{python}", "-c", probe, "{options}"), console_modes=("auto", "series-x", "series-s"),
            console_env="PROBE_DEVICE", console_env_values=(("series-x", "anaconda"), ("series-s", "lockhart")),
        ) for host in self.project.recipes})
        runner = Runner(self.output.append)
        for mode, expected in (("auto", "unset"), ("series-s", "lockhart"), ("series-x", "anaconda")):
            self.output.clear()
            self.library.launch(self.project, str(self.game), None, runner, console_mode=mode)
            self.assertIn(f"device {expected}\n", self.output, mode)
        # A VAR=value launch option still wins over the selector.
        self.output.clear()
        self.library.launch(self.project, str(self.game), None, runner, console_mode="series-s",
                            options="PROBE_DEVICE=custom")
        self.assertIn("device custom\n", self.output)

    def test_a_checkout_of_a_moved_upstream_follows_it(self):
        self.build()
        source = self.library.source(self.project)
        self.git(source, "remote", "set-url", "origin", "https://example.invalid/old/fixture.git")
        runner = Runner(self.output.append)
        with self.assertRaisesRegex(OperationError, "origin differs"):
            self.library.check_update(self.project, runner)
        self.project = replace(self.project, previous_repositories=("https://example.invalid/old/fixture",))
        self.assertEqual(self.library.check_update(self.project, runner).status, "Up to date")
        self.assertEqual(self.git(source, "config", "--get", "remote.origin.url"), self.project.repository)
        self.assertTrue(any("moved to" in line for line in self.output))

    def test_a_checkout_follows_a_moved_upstream_with_a_new_history_on_any_build(self):
        old = self.build()
        source = self.library.source(self.project)
        old_address = self.project.repository
        # The project moves (as VIctory-NVIDIA became Darner): a new repository whose history starts over, on a
        # branch of another name, and a build output the move must not touch.
        moved = self.root / "moved upstream"
        # The files without their history (Windows keeps Git's objects read-only, so they are not copied to delete).
        shutil.copytree(self.origin, moved, ignore=shutil.ignore_patterns(".git"))
        self.git(moved, "init", "-q", "-b", "trunk")
        self.git(moved, "config", "user.name", "Sunset Launcher Tests")
        self.git(moved, "config", "user.email", "sunset-tests@example.invalid")
        (moved / "game_runner.py").write_text("import sys\nprint('moved', sys.argv[1])\n", encoding="utf-8")
        self.git(moved, "add", ".")
        self.git(moved, "commit", "-qm", "First commit of the moved project")
        new = self.git(moved, "rev-parse", "HEAD")
        (source / "untracked.cache").write_text("kept", encoding="utf-8")
        self.project = replace(self.project, repository=moved.as_uri(), previous_repositories=(old_address,))
        # A plain build (no update asked) still moves: the old sources would not match the new recipe.
        self.assertEqual(self.library.build(self.project, False, Runner(self.output.append)), new)
        self.assertNotEqual(old, new)
        self.assertEqual(self.git(source, "config", "--get", "remote.origin.url"), moved.as_uri())
        self.assertEqual(self.git(source, "rev-parse", "--abbrev-ref", "@{upstream}"), "origin/trunk")
        self.assertEqual((source / "untracked.cache").read_text(encoding="utf-8"), "kept")
        self.assertTrue(any("Switching the checkout to origin/trunk" in line for line in self.output))
        # Then updates fast-forward as usual.
        (moved / "game_runner.py").write_text("import sys\nprint('later', sys.argv[1])\n", encoding="utf-8")
        self.git(moved, "commit", "-qam", "Later")
        self.assertEqual(self.build(update=True), self.git(moved, "rev-parse", "HEAD"))

    def test_a_checkout_imported_from_a_zip_moves_to_the_layers_new_repository(self):
        # Its first source came as a zip (as CNF's src.zip did): a local checkout with no origin.
        extracted = self.root / "Downloads" / "zipped"
        shutil.copytree(self.origin, extracted, ignore=shutil.ignore_patterns(".git"))
        zipped = replace(self.project, repository="", bundle="zipped", bundle_name="Fixture", bundle_marker="build.py")
        runner = Runner(self.output.append)
        self.assertTrue(self.library.import_bundle(zipped, extracted.parent, runner))
        imported = self.library.build(zipped, False, runner)
        source = self.library.source(self.project)
        (source / "untracked.cache").write_text("kept", encoding="utf-8")
        # Then the layer gets a repository: an update is offered, and its next build moves to the repository.
        tip = self.git(self.origin, "rev-parse", "HEAD")
        self.assertEqual(self.library.check_update(self.project, runner), UpdateCheck(tip, "Update available"))
        self.assertEqual(self.library.build(self.project, False, runner), tip)
        self.assertNotEqual(imported, tip)
        self.assertEqual(self.git(source, "config", "--get", "remote.origin.url"), self.project.repository)
        self.assertTrue(self.git(source, "rev-parse", "--abbrev-ref", "@{upstream}").startswith("origin/"))
        self.assertEqual((source / "untracked.cache").read_text(encoding="utf-8"), "kept")
        self.assertTrue(any("now comes from" in line for line in self.output))
        self.assertEqual(self.library.check_update(self.project, runner).status, "Up to date")

    def test_a_project_on_another_branch_is_cloned_and_updated_on_it(self):
        self.git(self.origin, "checkout", "-q", "-b", "dev")
        dev = self.commit_runner("dev")
        self.git(self.origin, "checkout", "-q", "-")
        self.commit_runner("default")
        self.project = replace(self.project, branch="dev")
        self.assertEqual(self.build(), dev)
        source = self.library.source(self.project)
        self.assertEqual(self.git(source, "rev-parse", "--abbrev-ref", "@{upstream}"), "origin/dev")
        self.git(self.origin, "checkout", "-q", "dev")
        later = self.commit_runner("later on dev")
        self.assertEqual(self.build(update=True), later)

    def test_check_reports_new_upstream_commit_without_fetching_or_rebuilding(self):
        first = self.build()
        source = self.library.source(self.project)
        fetch_head = source / ".git/FETCH_HEAD"
        before_fetch_head = fetch_head.read_bytes() if fetch_head.is_file() else None
        runner = Runner(self.output.append)
        self.assertEqual(self.library.check_update(self.project, runner).status, "Up to date")

        second = self.commit_runner("upstream update")
        result = self.library.check_update(self.project, runner)
        self.assertEqual(result.status, "Update available")
        self.assertEqual(result.revision, second)
        self.assertEqual(self.git(source, "rev-parse", "HEAD"), first)
        self.assertEqual(self.git(source, "rev-parse", "@{upstream}"), first)
        self.assertEqual(self.library.revision(self.project), first)
        self.assertEqual(fetch_head.read_bytes() if fetch_head.is_file() else None, before_fetch_head)

        self.build(update=True)
        self.assertEqual(self.library.check_update(self.project, runner).status, "Up to date")

    def test_check_uses_checkout_tracking_branch_and_reports_unavailable_remote(self):
        self.build()
        source = self.library.source(self.project)
        self.git(self.origin, "checkout", "-qb", "next")
        next_revision = self.commit_runner("next branch")
        self.git(source, "fetch", "-q", "origin")
        self.git(source, "checkout", "-qb", "local-next", "--track", "origin/next")
        self.build()
        runner = Runner(self.output.append)
        self.assertEqual(self.library.check_update(self.project, runner).revision, next_revision)

        self.origin.rename(self.origin.with_name("unavailable"))
        with self.assertRaisesRegex(OperationError, "git exited"):
            self.library.check_update(self.project, runner)
        self.assertEqual(self.library.revision(self.project), next_revision)

    def test_catalogued_unavailable_upstream_preserves_local_building_and_launch(self):
        original = self.build()
        self.origin.rename(self.origin.with_name("unavailable"))
        self.project = replace(self.project, upstream_unavailable="The original repository is unavailable.")
        runner = Runner(self.output.append)
        with self.assertRaisesRegex(OperationError, "original repository is unavailable"):
            self.library.check_update(self.project, runner)
        with self.assertRaisesRegex(OperationError, "original repository is unavailable"):
            self.library.build(self.project, True, runner)
        self.assertEqual(self.build(), original)
        self.library.launch(self.project, str(self.game), None, runner)
        self.assertIn(f"initial {self.game}\n", self.output)

    def test_revision_follows_the_build_record(self):
        revision = self.build()
        self.assertEqual(self.library.revision(self.project), revision)
        record = self.library.source(self.project).parent / "build.json"
        info = json.loads(record.read_text(encoding="utf-8"))
        # A record written again (another build) is read again, though its size stays the same.
        record.write_text(json.dumps({**info, "revision": "f" * len(revision)}), encoding="utf-8")
        os.utime(record, ns=(record.stat().st_atime_ns, record.stat().st_mtime_ns + 1_000_000))
        self.assertEqual(self.library.revision(self.project), "f" * len(revision))
        record.unlink()
        self.assertIsNone(self.library.revision(self.project))

    def test_unsuccessful_offline_rebuild_restores_the_previous_executable_and_record(self):
        original = self.build()
        self.origin.rename(self.origin.with_name("unavailable"))
        self.project = replace(self.project, upstream_unavailable="The original repository is unavailable.")
        source = self.library.source(self.project)
        artifact = source / "artifact.py"
        record = source.parent / "build.json"
        original_artifact = artifact.read_bytes()
        original_record = record.read_bytes()
        host, recipe = next(iter(self.project.recipes.items()))

        for ending, expected in (("raise SystemExit(7)", OperationError), ("print('cancel')", backend.Cancelled)):
            with self.subTest(ending=ending):
                script = f"from pathlib import Path; Path('artifact.py').write_text('incomplete'); {ending}"
                steps = (Step(("{python}", "-c", script), "Replace the fixture executable"),)
                project = replace(self.project, recipes={host: replace(recipe, steps=steps)})

                def output(line):
                    self.output.append(line)
                    if line == "cancel\n":
                        runner.cancel()

                runner = Runner(output)
                with self.assertRaises(expected):
                    self.library.build(project, False, runner)
                self.assertEqual(artifact.read_bytes(), original_artifact)
                self.assertEqual(record.read_bytes(), original_record)
                self.assertEqual(self.library.revision(project), original)
                self.assertFalse(list(source.parent.glob(".build-backup-*")))

        self.library.launch(self.project, str(self.game), None, Runner(self.output.append))
        self.assertIn(f"initial {self.game}\n", self.output)

    def test_delete_generated_files_keeps_checkout_game_and_modified_outputs(self):
        with (self.origin / "build.py").open("a", encoding="utf-8") as build:
            build.write("from pathlib import Path\n")
            for name in ("provider.dll", "changed.dll"):
                build.write(f"Path({name!r}).write_bytes(b'compiled')\n")
        (self.origin / ".gitignore").write_text("artifact.py\n*.dll\n", encoding="utf-8")
        self.commit_runner("companion binaries")
        host, recipe = next(iter(self.project.recipes.items()))
        recipe = replace(recipe, companion_outputs=("provider.dll", "changed.dll"))
        self.project = replace(self.project, recipes={host: recipe})
        built = self.build()
        source = self.library.source(self.project)
        (source / "changed.dll").write_text("manual replacement", encoding="utf-8")
        for path in (source / "extra.dll", self.library.prefix(self.project) / "saves", self.game):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"user data")

        self.library.delete_build(self.project, Runner(self.output.append))

        self.assertFalse((source / "artifact.py").exists())
        self.assertFalse((source / "provider.dll").exists())
        self.assertEqual((source / "changed.dll").read_text(encoding="utf-8"), "manual replacement")
        self.assertIn("Kept changed output changed.dll.\n", self.output)
        self.assertTrue((source / "game_runner.py").is_file())
        for path in (source / "extra.dll", self.library.prefix(self.project) / "saves", self.game):
            self.assertEqual(path.read_bytes(), b"user data")
        self.assertFalse(self.library.has_build_record(self.project))
        self.assertIsNone(self.library.revision(self.project))
        self.assertEqual(self.build(update=True), built)

    def test_delete_legacy_build_only_removes_its_executable(self):
        built = self.build()
        source = self.library.source(self.project)
        record = source.parent / "build.json"
        record.write_text(json.dumps({"artifact": "artifact.py", "revision": built}), encoding="utf-8")
        os.utime(record, ns=(record.stat().st_atime_ns, max(record.stat().st_mtime_ns, (source / "artifact.py").stat().st_ctime_ns)))
        (source / "other.dll").touch()

        self.library.delete_build(self.project, Runner(self.output.append))

        self.assertFalse((source / "artifact.py").exists())
        self.assertTrue((source / "other.dll").is_file())

    def test_delete_does_not_follow_a_redirected_checkout(self):
        self.build()
        source = self.library.source(self.project)
        elsewhere = self.root / "other checkout"
        source.rename(elsewhere)
        try:
            source.symlink_to(elsewhere, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"Directory symlinks are unavailable: {error}")

        self.library.delete_build(self.project, Runner(self.output.append))

        self.assertTrue((elsewhere / "artifact.py").is_file())
        self.assertTrue(source.is_symlink())

    def test_missing_system_python_is_reported_before_cloning(self):
        with patch.object(backend, "host_python", return_value=None):
            with self.assertRaisesRegex(OperationError, "Python 3.10 or newer"):
                self.build()
        self.assertFalse(self.library.source(self.project).exists())

    def test_missing_rust_target_stops_before_build_and_preserves_existing_artifact(self):
        built_revision = self.build()
        host, recipe = next(iter(self.project.recipes.items()))
        recipe = replace(recipe, rust_target="x86_64-pc-windows-msvc")
        self.project = replace(self.project, recipes={host: recipe})
        runner = Runner(self.output.append)
        with (
            patch.object(backend.shutil, "which", return_value="tool-is-on-path"),
            patch.object(runner, "run", return_value=str(self.root / "missing-target-lib")),
        ):
            with self.assertRaisesRegex(SetupRequired, "rustup target add x86_64-pc-windows-msvc"):
                self.library.build(self.project, False, runner)
        self.assertEqual(self.library.revision(self.project), built_revision)

    def test_tuxbox_reports_dxc_and_sdk_together_before_cloning(self):
        host, recipe = next(iter(self.project.recipes.items()))
        recipe = replace(recipe, needs_dxc=True, needs_xwin_sdk=True)
        self.project = replace(self.project, recipes={host: recipe})
        with (
            patch.dict(os.environ, {"DXC": str(self.root / "missing-dxc"), "XWIN_SDK_ROOT": str(self.root / "missing-sdk")}),
            self.assertRaisesRegex(SetupRequired, "DirectX Shader Compiler.*Windows SDK/CRT cache"),
        ):
            self.build(update=True)
        self.assertFalse(self.library.source(self.project).exists())

    def test_failed_fetch_preserves_the_previous_build(self):
        first = self.build()
        self.origin.rename(self.origin.with_name("unavailable"))
        with self.assertRaisesRegex(OperationError, "git.*exited with code"):
            self.build(update=True)
        self.assertEqual(self.library.revision(self.project), first)

    def restart_history(self, message):
        """Upstream publishes a release as a new first commit, as larp-more-better does."""
        branch = self.git(self.origin, "symbolic-ref", "--short", "HEAD")
        self.git(self.origin, "checkout", "-q", "--orphan", "fresh")
        revision = self.commit_runner(message)
        self.git(self.origin, "branch", "-M", "fresh", branch)
        return revision

    def test_update_follows_an_upstream_that_restarts_its_history(self):
        runner = Runner(self.output.append)
        self.build()
        for message in ("second release", "third release"):
            latest = self.restart_history(message)
            self.assertEqual(self.library.check_update(self.project, runner).status, "Update available")
            # Looking at the changes fetches them; the update still finds its way.
            self.library.upstream_changes(self.project, runner)
            self.assertEqual(self.library.check_update(self.project, runner).status, "Update available")
            self.assertEqual(self.build(update=True), latest)
            self.assertEqual(self.library.check_update(self.project, runner).status, "Up to date")
        # And goes on as usual from there.
        self.assertEqual(self.build(update=True), latest)
        self.assertEqual(self.commit_runner("ordinary commit"), self.build(update=True))

    def test_update_keeps_local_commits_when_upstream_restarts_its_history(self):
        runner = Runner(self.output.append)
        self.build()
        source = self.library.source(self.project)
        (source / "mine.txt").write_text("mine", encoding="utf-8")
        self.git(source, "add", "mine.txt")
        self.git(source, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "mine")
        mine = self.build()
        self.restart_history("second release")
        self.library.upstream_changes(self.project, runner)
        self.assertEqual(self.library.check_update(self.project, runner).status, "Upstream diverged")
        with self.assertRaises(OperationError):
            self.build(update=True)
        self.assertEqual(self.git(source, "rev-parse", "HEAD"), mine)

    def test_update_preserves_local_tracked_edits(self):
        first = self.build(update=True)
        tracked = self.library.source(self.project) / "game_runner.py"
        tracked.write_text("# A local edit\n", encoding="utf-8")
        self.commit_runner("upstream update")

        with self.assertRaisesRegex(OperationError, "local tracked changes"):
            self.build(update=True)
        self.assertEqual(tracked.read_text(encoding="utf-8"), "# A local edit\n")
        self.assertEqual(self.library.revision(self.project), first)

    def test_successful_command_without_artifact_invalidates_previous_build(self):
        self.build()
        host, recipe = next(iter(self.project.recipes.items()))
        broken_recipe = replace(
            recipe, steps=(Step(("{python}", "-c", "print('no application output')"), "Empty build"),),
        )
        self.project = replace(self.project, recipes={host: broken_recipe})
        with self.assertRaisesRegex(OperationError, "did not produce artifact.py"):
            self.build()
        self.assertIsNone(self.library.revision(self.project))
