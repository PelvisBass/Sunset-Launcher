"""Start Qt offscreen and exercise project settings without touching user data."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QWidget

from sunset_launcher.__main__ import apply_theme
from sunset_launcher.backend import Library, OperationError, UpdateCheck, recipe_for
from sunset_launcher.proton import ProtonInstall
from sunset_launcher.ui import Hero, MainWindow


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["sunset-launcher-tests", "-platform", "offscreen"])
        apply_theme(cls.app)

    @patch.object(sys, "platform", "linux")  # The full catalog, including the Linux-only xmem layers
    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_project_selection_and_installed_artwork(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            test_proton = ProtonInstall("Test Proton", data / "proton")
            with patch("sunset_launcher.ui.discover_proton", return_value=[test_proton]):
                window = MainWindow(data, check_updates_on_startup=False)
                try:
                    window.show()
                    self.app.processEvents()
                    self.assertFalse(window.findChild(Hero).art.isNull())
                    self.assertEqual(window.selected.key, "nvidia")
                    self.assertEqual(window.runtime_box.isVisible(), sys.platform.startswith("linux"))
                    if sys.platform.startswith("linux"):
                        window.proton.setCurrentIndex(1)
                    game_path = str(data / "My Game.exe")
                    window.game.setText(game_path)

                    window.rows["xmem"].click()
                    self.assertEqual(window.selected.key, "xmem")
                    self.assertTrue(window.runtime_box.isHidden())
                    self.assertEqual(window.game.text(), game_path)
                    game_path = str(data / "Other Game.exe")
                    window.game.setText(game_path)
                    window.rows["nvidia"].click()
                    self.assertEqual(window.game.text(), game_path)
                    if sys.platform.startswith("linux"):
                        self.assertEqual(window.proton.currentData(), test_proton)
                finally:
                    window.close()

    def test_windows_hides_linux_only_projects_and_proton_controls(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"):
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            try:
                window.show()
                self.app.processEvents()
                self.assertNotIn("xmem", window.rows)
                self.assertEqual([project.key for project in window.project_list.projects()],
                                 ["nvidia", "tuff", "razda4a", "miranda", "nvidia_rt", "cnf", "cnf_package", "gimzzy", "gimzzy_package", "dilih_package", "neo_package", "minixs", "vodka", "more_better", "more_better_package", "whiplash_nvidia", "whiplash_amd"])
                for key, row in window.rows.items():
                    row.click()
                    self.assertTrue(window.runtime_box.isHidden(), key)
                    self.assertEqual(row.runtime.text(), "Native")
                    self.assertNotIn("DXVK", window.launch_options.placeholderText())
            finally:
                window.close()

    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_preset_lists_built_in_settings_and_marks_overrides(self):
        from PySide6.QtWidgets import QDialog, QPlainTextEdit

        shown = []

        def capture(dialog):
            shown.append((dialog.windowTitle(), dialog.findChild(QPlainTextEdit).toPlainText()))
            return 0

        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"):
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            try:
                window.show()
                window.rows["razda4a"].click()
                self.assertFalse(window.preset.isHidden())
                window.launch_options.setText("VICTORY_PIPELINE_WORKERS=4 -- --windowed")
                with patch.object(QDialog, "exec", capture):
                    window.preset.click()
                title, text = shown[0]
                self.assertEqual(title, "RAZDA4A ENGINE preset")
                self.assertIn("VICTORY_PIPELINE_WORKERS=4    (yours, preset 2)", text)
                self.assertIn("VICTORY_THIN_THREADS=5", text)
            finally:
                window.close()

    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_the_console_is_picked_saved_and_sent_with_a_launch(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"):
            data = Path(directory)
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                window.show()
                window.rows["whiplash_amd"].click()
                # Game settings are the layer's own: only the console and Launch options are here.
                self.assertFalse(hasattr(window, "choices_section"))
                self.assertFalse(window.console_mode_box.isHidden())
                self.assertEqual(window.console_mode.currentData(), "series-x")
                index = window.console_mode.findData("series-s")
                window.console_mode.setCurrentIndex(index)
                window.console_mode.activated.emit(index)
                game = data / "game.exe"
                game.touch()
                window.game.setText(str(game))
                with patch.object(window, "_begin_job") as begin:
                    window._start((window.selected,), "launch")
                self.assertEqual(begin.call_args.args[0].console_mode, "series-s")
            finally:
                window.close()
            # Saved for next time.
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                window.rows["whiplash_amd"].click()
                self.assertEqual(window.console_mode.currentData(), "series-s")
                # The Darner family's console is its F1 menu's.
                window.rows["nvidia_rt"].click()
                self.assertTrue(window.console_mode_box.isHidden())
            finally:
                window.close()

    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_the_saves_page_lists_saves_and_copies_one_to_another_layer(self):
        from PySide6.QtWidgets import QInputDialog

        from sunset_launcher import saves
        from sunset_launcher.ui import SAVES_PAGE

        title = "7952987A"
        slot = f"saves/{saves.USER}/{saves.scid(title)}/Player~333dc56ddffd8ea0/v10/0"
        with TemporaryDirectory() as directory:
            data = Path(directory)
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                darner = next(project for project in window._installed_projects() if project.key == "nvidia")
                larp = next(project for project in window._installed_projects() if project.key == "cnf")
                source = window.library.save_data(darner) / title / slot
                source.parent.mkdir(parents=True)
                source.write_text("level 7", encoding="utf-8")
                window._show_page(SAVES_PAGE)
                page = window.saves_page
                self.assertEqual(page.tree.topLevelItemCount(), 1)
                row = page.tree.topLevelItem(0)
                self.assertEqual((row.text(0), row.text(1)), ("Darner", title))
                self.assertFalse(page.copy.isEnabled())
                page.tree.setCurrentItem(row)
                self.assertTrue(page.copy.isEnabled())
                with (
                    patch.object(QInputDialog, "getItem", return_value=(larp.name, True)),
                    patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
                ):
                    page.copy.click()
                copied = window.library.save_data(larp) / title / slot
                self.assertEqual(copied.read_text(encoding="utf-8"), "level 7")
                self.assertEqual(page.tree.topLevelItemCount(), 2)
            finally:
                window.close()

    def test_newer_launcher_release_is_offered(self):
        from sunset_launcher import __version__
        from sunset_launcher.ui import latest_release

        major, minor, patch_level = map(int, __version__.split("."))
        newer = f"v{major}.{minor + 1}.0"
        listing = "\n".join(f"{'a' * 40}\trefs/tags/{tag}" for tag in (f"v{__version__}", newer, "v0.0.9", "nightly"))
        self.assertEqual(latest_release(listing), newer)
        self.assertIsNone(latest_release(f"{'a' * 40}\trefs/tags/v{__version__}"))
        self.assertIsNone(latest_release(""))
        with TemporaryDirectory() as directory:
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            try:
                window.show()
                self.assertTrue(window.launcher_update.isHidden())
                window._show_launcher_release(newer)
                self.assertFalse(window.launcher_update.isHidden())
                self.assertIn(newer, window.launcher_update.text())
            finally:
                window.close()

    @patch.object(sys, "platform", "linux")  # The full catalog makes the project list taller than the panel
    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_details_panel_keeps_its_natural_height(self):
        from PySide6.QtWidgets import QFrame

        with TemporaryDirectory() as directory:
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            try:
                window.resize(1180, 1020)
                window.show()
                self.app.processEvents()
                detail = window.findChild(QFrame, "detail")
                self.app.processEvents()
                # Not stretched to the taller list, and nothing inside clipped.
                lowest = max(child.geometry().bottom() for child in detail.findChildren(QWidget)
                             if child.parent() is detail and child.isVisible())
                self.assertEqual(detail.y(), window.project_list.y())
                self.assertLessEqual(lowest, detail.height())
                # Only the panel's own bottom margin below its last control: it isn't stretched.
                self.assertLess(detail.height() - lowest, 30)
            finally:
                window.close()

    @patch.object(sys, "platform", "linux")  # The full catalog, including the Linux-only xmem layers
    def test_launch_options_are_saved_per_project(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                window.rows["nvidia"].click()
                self.assertIn("DARNER_X", window.launch_options.placeholderText())
                window.launch_options.setText("DARNER_LOG=warn")
                window.rows["xmem"].click()
                self.assertEqual(window.launch_options.text(), "")
                self.assertEqual(window.launch_options.placeholderText(), recipe_for(window.selected).options_hint)
                window.launch_options.setText("--offline")
                window.rows["nvidia"].click()
                self.assertEqual(window.launch_options.text(), "DARNER_LOG=warn")
            finally:
                window.close()
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                window.rows["xmem"].click()
                self.assertEqual(window.launch_options.text(), "--offline")
            finally:
                window.close()

    def test_console_mode_is_saved_and_passed_to_the_launch_job(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"):
            data = Path(directory)
            for saved_mode in ("series-x", "series-s"):
                window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
                try:
                    # Whiplash AMD and CNF default to Series X. RAZDA4A ENGINE defaults to Series S.
                    window.rows["razda4a"].click()
                    self.assertEqual(window.console_mode.currentData(), "series-s")
                    window.rows["whiplash_amd"].click()
                    self.assertFalse(window.console_mode_box.isHidden())
                    self.assertEqual(window.console_mode.currentData(), "series-x")
                    window.rows["cnf"].click()
                    self.assertFalse(window.console_mode_box.isHidden())
                    self.assertEqual(window.console_mode.currentData(), saved_mode)
                    series_s = window.console_mode.findData("series-s")
                    window.console_mode.setCurrentIndex(series_s)
                    window.console_mode.activated.emit(series_s)
                    game = data / "game.exe"
                    game.touch()
                    window.game.setText(str(game))
                    with patch.object(window, "_begin_job") as begin:
                        window._start((window.selected,), "launch")
                    self.assertEqual(begin.call_args.args[0].console_mode, "series-s")
                finally:
                    window.close()

    def test_the_window_mode_is_offered_for_larp_saved_and_sent_with_a_launch(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"):
            data = Path(directory)
            for expected in ("", "borderless"):
                window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
                try:
                    window.rows["whiplash_amd"].click()
                    self.assertTrue(window.display_mode_box.isHidden())
                    window.rows["cnf"].click()
                    self.assertFalse(window.display_mode_box.isHidden())
                    # Game's choice first: larp's F10 and Alt+Enter keep the say until another is picked.
                    self.assertEqual(window.display_mode.currentData(), expected)
                    borderless = window.display_mode.findData("borderless")
                    window.display_mode.setCurrentIndex(borderless)
                    window.display_mode.activated.emit(borderless)
                    game = data / "game.exe"
                    game.touch()
                    window.game.setText(str(game))
                    with patch.object(window, "_begin_job") as begin:
                        window._start((window.selected,), "launch")
                    self.assertEqual(begin.call_args.args[0].display_mode, "borderless")
                finally:
                    window.close()

    def test_the_centered_window_is_offered_on_plasma_only(self):
        with TemporaryDirectory() as directory:
            for supported in (True, False):
                with patch("sunset_launcher.ui.centered.supported", return_value=supported):
                    window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
                    try:
                        window.rows["cnf"].click()
                        self.assertEqual(window.display_mode.findData("centered") >= 0, supported)
                    finally:
                        window.close()

    def test_the_frame_rate_cap_is_offered_for_vodka_saved_and_sent_with_a_launch(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "linux"):
            data = Path(directory)
            for expected in ("60", ""):
                window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
                try:
                    window.rows["cnf"].click()
                    self.assertTrue(window.frame_rate_box.isHidden())
                    window.rows["vodka"].click()
                    self.assertFalse(window.frame_rate_box.isHidden())
                    # VODKA's own start, 60, until another is picked.
                    self.assertEqual(window.frame_rate.currentData(), expected)
                    free = window.frame_rate.findData("")
                    window.frame_rate.setCurrentIndex(free)
                    window.frame_rate.activated.emit(free)
                    game = data / "game.exe"
                    game.touch()
                    window.game.setText(str(game))
                    with patch.object(window, "_begin_job") as begin:
                        window._start((window.selected,), "launch")
                    self.assertEqual(begin.call_args.args[0].frame_rate, "")
                finally:
                    window.close()

    def test_vodkas_resolution_and_fixes_are_offered_saved_and_sent_with_a_launch(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "linux"):
            data = Path(directory)
            for first in (True, False):
                window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
                try:
                    window.rows["cnf"].click()
                    self.assertTrue(window.pickers.isHidden())
                    self.assertEqual(window.picker_controls, {})
                    window.rows["vodka"].click()
                    self.assertFalse(window.pickers.isHidden())
                    controls = window.picker_controls
                    self.assertEqual(list(controls), ["resolution", "rain_fix"])
                    self.assertIsInstance(controls["resolution"], QComboBox)
                    if first:
                        # Nothing picked yet: the game's own size and both fixes off.
                        self.assertEqual({key: control.currentData() for key, control in controls.items()},
                                         {"resolution": "", "rain_fix": ""})
                        for key, value in (("resolution", "2560x1440"), ("rain_fix", "1")):
                            index = controls[key].findData(value)
                            controls[key].setCurrentIndex(index)
                            controls[key].activated.emit(index)
                        continue
                    # Kept for the next start; a launch sends them, other actions do not.
                    game = data / "game.exe"
                    game.touch()
                    window.game.setText(str(game))
                    with patch.object(window, "_begin_job") as begin:
                        window._start((window.selected,), "launch")
                    self.assertEqual(begin.call_args.args[0].picks,
                                     {"resolution": "2560x1440", "rain_fix": "1"})
                    with patch.object(window, "_begin_job") as begin:
                        window._start((window.selected,), "warm")
                    self.assertIsNone(begin.call_args.args[0].picks)
                    # larp-more-better has one: its weather fix, on unless turned off.
                    window.rows["more_better"].click()
                    self.assertEqual(list(window.picker_controls), ["weather_fix"])
                    self.assertEqual(window.picker_controls["weather_fix"].currentData(), "")
                finally:
                    window.close()

    def test_turning_hdr_on_picks_a_proton_with_wayland_and_is_sent_with_a_launch(self):
        from sunset_launcher.proton import ProtonInstall

        with TemporaryDirectory() as directory, patch.object(sys, "platform", "linux"):
            data = Path(directory)
            installs = []
            for name in ("Proton - Experimental", "GE-Proton11-17"):
                (data / name / "files/lib/wine/x86_64-unix").mkdir(parents=True)
                (data / name / "proton").write_text("PROTON_ENABLE_WAYLAND PROTON_ENABLE_HDR", encoding="utf-8")
                installs.append(ProtonInstall(name, data / name / "proton"))
            (data / "GE-Proton11-17/files/lib/wine/x86_64-unix/winewayland.so").touch()
            window = MainWindow(data / "launcher", scan_runtime=False, check_updates_on_startup=False)
            try:
                with patch("sunset_launcher.ui.discover_proton", return_value=installs):
                    window.scan_proton()
                window.rows["tuff"].click()
                self.assertTrue(window.hdr_box.isHidden())
                window.rows["cnf"].click()
                self.assertFalse(window.hdr_box.isHidden())
                self.assertIs(window.hdr.currentData(), False)
                window.proton.setCurrentIndex(1)
                window.hdr.setCurrentIndex(1)
                window.hdr.activated.emit(1)
                self.assertEqual(window._chosen_proton().name, "GE-Proton11-17")
                window.rows["vodka"].click()
                self.assertIs(window.hdr.currentData(), False)
                window.rows["cnf"].click()
                self.assertIs(window.hdr.currentData(), True)
                game = data / "game.exe"
                game.touch()
                window.game.setText(str(game))
                with patch.object(window, "_begin_job") as begin:
                    window._start((window.selected,), "launch")
                self.assertIs(begin.call_args.args[0].hdr, True)
            finally:
                window.close()

    def test_console_toggle_behaves_like_a_selector(self):
        from sunset_launcher.ui import SegmentedControl

        control = SegmentedControl()
        chosen = []
        control.activated.connect(chosen.append)
        for text, data in (("Automatic", "auto"), ("Series X", "series-x"), ("Series S", "series-s")):
            control.addItem(text, data)
        self.assertEqual((control.count(), control.currentData()), (3, "auto"))
        control.setCurrentIndex(control.findData("series-s"))
        self.assertEqual(control.currentData(), "series-s")
        self.assertEqual(chosen, [])  # Only a click reports a choice, as with QComboBox.activated.
        control._group.button(1).click()
        self.assertEqual((chosen, control.currentData()), ([1], "series-x"))
        control.clear()
        control.addItem("Series S", "series-s")
        self.assertEqual((control.count(), control.currentData(), control.findData("auto")), (1, "series-s", -1))
        self.assertEqual(len(control.findChildren(QWidget)), 1)

    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_console_toggle_gets_its_full_height_after_switching_layers(self):
        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"):
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            try:
                window.show()
                self.app.processEvents()
                for key in ("whiplash_amd", "cnf", "razda4a"):
                    window.rows[key].click()
                    self.app.processEvents()
                    self.assertGreaterEqual(window.console_mode.height(), window.console_mode.sizeHint().height(), key)
            finally:
                window.close()

    def test_shared_game_path_migrates_an_executable_and_remembers_clear(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            executable = data / "Game with spaces.exe"
            executable.touch()
            settings = QSettings(str(data / "preferences.ini"), QSettings.Format.IniFormat)
            settings.setValue("project", "nvidia")
            settings.setValue("game/nvidia", str(data))
            settings.setValue("game/tuff", str(executable))
            settings.sync()

            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                self.assertEqual(window.game.text(), str(executable))
                window.rows["tuff"].click()
                self.assertEqual(window.game.text(), str(executable))
            finally:
                window.close()

            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                self.assertEqual(window.game.text(), str(executable))
                window.game.clear()
            finally:
                window.close()

            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                self.assertEqual(window.game.text(), "")
                self.assertEqual(window.settings.value("game/nvidia"), str(data))
            finally:
                window.close()

    def test_whiplash_install_asks_for_the_extracted_zip_and_builds_both_layers(self):
        with TemporaryDirectory() as directory:
            extracted = Path(directory) / "Whiplash"
            for name in ("Whiplash-AMD", "Whiplash-NVIDIA", "Whiplash-Launcher"):
                (extracted / name).mkdir(parents=True)
            for name in ("Whiplash-AMD", "Whiplash-NVIDIA"):
                (extracted / name / "Cargo.toml").touch()
            window = MainWindow(Path(directory) / "data", scan_runtime=False, check_updates_on_startup=False)
            try:
                amd, nvidia = (window._project(key) for key in ("whiplash_amd", "whiplash_nvidia"))
                card = window.install_cards["whiplash_amd"]
                window.build_tools_card = None  # Windows' build tools check is covered on its own.
                self.assertFalse(card.repository.isEnabled())
                with patch.object(window, "_start") as start, patch(
                    "sunset_launcher.ui.QFileDialog.getExistingDirectory", return_value=str(extracted / "Whiplash-AMD"),
                ):
                    window._install(amd)
                start.assert_called_once_with((amd, nvidia), "scan", install_tools=False, bundle_folder=extracted / "Whiplash-AMD")
                with patch.object(window, "_start") as start, patch(
                    "sunset_launcher.ui.QFileDialog.getExistingDirectory", return_value=directory,
                ), patch.object(QMessageBox, "warning") as warning:
                    window._install(nvidia)
                start.assert_not_called()
                warning.assert_called_once()
            finally:
                window.close()

    @patch.object(sys, "platform", "linux")  # The full catalog, including the Linux-only xmem layers
    @patch.object(Library, "revision", lambda self, project: "a" * 40)  # Every layer installed
    def test_project_order_persists_and_drives_update_all(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            window.settings.setValue("projectOrder", ["tuff", "retired", "tuff", "nvidia"])
            window.close()
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                self.assertEqual([project.key for project in window.project_list.projects()],
                                 ["tuff", "nvidia", "xmem", "xmem_nvidia", "razda4a", "miranda", "nvidia_rt", "cnf", "cnf_package", "gimzzy", "gimzzy_package", "dilih_package", "neo_package", "minixs", "vodka", "more_better", "more_better_package", "mythical", "nativ64", "whiplash_nvidia", "whiplash_amd"])
                window.project_list.move_row(window.rows["nvidia"], 0)
                window.project_list.move_row(window.rows["tuff"], len(window.rows))
                self.assertEqual(window.selected.key, "nvidia")
            finally:
                window.close()
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                projects = window.project_list.projects()
                self.assertEqual([project.key for project in projects],
                                 ["nvidia", "xmem", "xmem_nvidia", "razda4a", "miranda", "nvidia_rt", "cnf", "cnf_package", "gimzzy", "gimzzy_package", "dilih_package", "neo_package", "minixs", "vodka", "more_better", "more_better_package", "mythical", "nativ64", "whiplash_nvidia", "whiplash_amd", "tuff"])
                with patch.object(window, "_start") as start:
                    window.update_all.click()
                    # Gimzzy and the Whiplash layers come from zips chosen by hand: a newer one is imported with their
                    # own Update. Layers from GitHub releases update with the rest. Layers whose upstream is gone have
                    # nothing to update from.
                    updated = tuple(project for project in projects if not project.upstream_unavailable
                                    and (not project.bundle or project.release is not None))
                    self.assertTrue({"cnf_package", "dilih_package", "neo_package"} <= {p.key for p in updated})
                    self.assertFalse({"gimzzy_package", "whiplash_amd"} & {p.key for p in updated})
                    start.assert_called_once_with(updated, "update")
            finally:
                window.close()

    def test_a_layer_from_github_releases_installs_and_updates_without_a_folder(self):
        with TemporaryDirectory() as directory:
            window = MainWindow(Path(directory) / "data", scan_runtime=False, check_updates_on_startup=False)
            try:
                neo = window._project("neo_package")
                window.build_tools_card = None
                self.assertTrue(window.install_cards["neo_package"].repository.isEnabled())
                self.assertIn("GitHub", window.install_cards["neo_package"].install.toolTip())
                with patch.object(window, "_start") as start, patch(
                    "sunset_launcher.ui.QFileDialog.getExistingDirectory", side_effect=AssertionError("asked for a folder"),
                ):
                    window._install(neo)
                    start.assert_called_once_with((neo,), "scan", install_tools=False, bundle_folder=None)
                    start.reset_mock()
                    window.selected = neo
                    window._update_selected()
                    start.assert_called_once_with((neo,), "update")
            finally:
                window.close()

    def test_a_layer_without_its_upstream_can_still_launch_an_existing_build(self):
        from dataclasses import replace

        import sunset_launcher.ui as ui

        gone = tuple(replace(project, upstream_unavailable="Gone from GitHub.") if project.key == "tuff" else project
                     for project in ui.PROJECTS)
        import sunset_launcher.catalog as catalog

        with TemporaryDirectory() as directory, patch.object(sys, "platform", "win32"), patch.object(ui, "PROJECTS", gone), \
                patch.object(catalog, "PROJECTS", gone):
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            try:
                with patch.object(window.library, "revision", side_effect=lambda project: "a" * 40 if project.key == "tuff" else None):
                    window.rows["tuff"].click()
                    window.game.setText(str(Path(directory) / "game.exe"))
                    self.assertEqual(window.rows["tuff"].status.text(), "Upstream unavailable")
                    self.assertFalse(window.repository.isEnabled())
                    self.assertFalse(window.update.isEnabled())
                    self.assertFalse(window.check_updates.isEnabled())
                    self.assertTrue(window.launch.isEnabled())
            finally:
                window.close()

    def test_shader_cache_size_refreshes_after_a_launch_ends(self):
        with TemporaryDirectory() as directory:
            data = Path(directory).resolve()
            game = data / "game.exe"
            game.touch()
            proton = ProtonInstall("Test Proton", data / "proton")
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                window.rows["tuff"].click()
                project = window.selected
                if recipe_for(project) is None:
                    self.skipTest("The fixture requires a supported launch platform")
                window.game.setText(str(game))
                shader = window.library.project_dir(project) / "runtime/cache/shaders/ab" / ("c" * 62)
                shader.parent.mkdir(parents=True)

                for size, result in ((8, "Launch finished"), (16, "1 failed"), (32, "Stopped")):
                    with self.subTest(result=result):
                        def launch(_project, _game, _proton, runner, **_options):
                            shader.write_bytes(b"VSH1" + bytes(size - 4))
                            if result == "1 failed":
                                raise OperationError("Fixture launch failed.")
                            if result == "Stopped":
                                runner.cancel()
                                runner.check_cancelled()

                        with (
                            patch.object(window.library, "launch", side_effect=launch),
                            patch.object(window.library, "revision", return_value="a" * 40),
                            patch.object(window, "_chosen_proton", return_value=proton),
                        ):
                            window._refresh_actions()
                            window.launch.click()
                            self.assertIsNotNone(window.thread)
                            finished = QEventLoop()
                            watchdog = QTimer()
                            watchdog.setSingleShot(True)
                            watchdog.timeout.connect(finished.quit)
                            window.thread.finished.connect(finished.quit)
                            watchdog.start(3000)
                            finished.exec()
                            self.assertIsNone(window.thread)
                            self.assertEqual(window.shader_sizes[project.key], size)
                            self.assertTrue(window.clear_shaders.isEnabled())
                            self.assertEqual(window.summary.text(), result)
            finally:
                window.close()

    def test_check_button_compares_built_projects_and_shows_upstream_commit(self):
        with TemporaryDirectory() as directory:
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            window._select(next(item for item in window.project_list.projects() if item.key == "razda4a"))
            project = window.selected
            before, after = "a" * 40, "b" * 40
            try:
                self.assertFalse(window.check_updates.isEnabled())
                with (
                    patch.object(window.library, "revision", side_effect=lambda item: before if item == project else None),
                    patch.object(window.library, "check_update", return_value=UpdateCheck(after, "Update available")) as check,
                ):
                    window._refresh()
                    self.assertTrue(window.check_updates.isEnabled())
                    window.check_updates.click()
                    self.assertFalse(window.check_updates.isEnabled())
                    finished = QEventLoop()
                    window.thread.finished.connect(finished.quit)
                    QTimer.singleShot(3000, finished.quit)
                    finished.exec()
                    self.assertEqual(check.call_count, 1)
                    self.assertEqual(window.rows[project.key].status.text(), "Update available")
                    self.assertIn(after, window.revision.toolTip())
                    self.assertEqual(window.summary.text(), "Update check complete")
            finally:
                window.close()

    def test_delete_requires_confirmation_and_refreshes_build_status(self):
        with TemporaryDirectory() as directory:
            window = MainWindow(Path(directory), scan_runtime=False, check_updates_on_startup=False)
            window._select(next(item for item in window.project_list.projects() if item.key == "razda4a"))
            project = window.selected
            recipe = recipe_for(project)
            if recipe is None:
                window.close()
                self.skipTest("The fixture requires a supported build platform")
            self.assertFalse(window.delete.isEnabled())
            source = window.library.source(project)
            artifact = source / recipe.artifact
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b"fixture")
            (source.parent / "build.json").write_text(
                json.dumps({"artifact": recipe.artifact, "revision": "fixture",
                            "outputs": {recipe.artifact: window.library._digest(artifact)}}), encoding="utf-8",
            )
            try:
                window.show()
                window._refresh()
                self.assertTrue(window.delete.isEnabled())
                QTimer.singleShot(0, lambda: self.app.activeModalWidget().button(QMessageBox.StandardButton.Cancel).click())
                window.delete.click()
                self.assertTrue(artifact.is_file())
                self.assertIsNone(window.thread)

                def confirm():
                    dialog = self.app.activeModalWidget()
                    for choice in dialog.buttons():
                        if dialog.buttonRole(choice) == QMessageBox.ButtonRole.DestructiveRole:
                            choice.click()
                            break

                QTimer.singleShot(0, confirm)
                window.delete.click()
                finished = QEventLoop()
                watchdog = QTimer()
                watchdog.setSingleShot(True)
                watchdog.timeout.connect(finished.quit)
                if window.thread is not None:
                    window.thread.finished.connect(finished.quit)
                    watchdog.start(3000)
                    finished.exec()
                self.assertIsNone(window.thread)
                self.assertEqual(window.rows[project.key].status.text(), "Not built")
                self.assertFalse(window.delete.isEnabled())
                self.assertFalse(artifact.exists())
            finally:
                window.close()
