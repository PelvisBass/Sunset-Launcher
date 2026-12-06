"""The Custom page: layers added from a repository's address, checked in a window before they build."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from sunset_launcher import custom
from sunset_launcher.__main__ import apply_theme
from sunset_launcher.catalog import CUSTOM_PROJECTS, Recipe, Step
from sunset_launcher.custom import Finding
from sunset_launcher.detect import Detection, base_project
from sunset_launcher.ui import CUSTOM_PAGE, MainWindow

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_custom import fox_repository  # noqa: E402

HOST = "windows" if sys.platform == "win32" else "linux"


def layer(key: str = "custom-fox") -> custom.Saved:
    project = base_project("https://example.org/someone/fox", key=key)
    recipe = Recipe(dependencies=("cargo",), steps=(Step(("cargo", "build"), "Build fox"),), artifact="fox.exe",
                    command=("{artifact}", "play", "{game}", "{options}"), runtime="native")
    from dataclasses import replace
    return custom.Saved(replace(project, name="Fox", description="A layer.", recipes={HOST: recipe}), "Rust")


class CustomPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["sunset-launcher-tests", "-platform", "offscreen"])
        apply_theme(cls.app)

    def tearDown(self):
        CUSTOM_PROJECTS.clear()

    def test_saved_layers_get_a_card_and_a_library_row(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            custom.save(data, layer())
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                self.assertEqual(window.nav.button(CUSTOM_PAGE).title.text(), "Custom")
                from PySide6.QtWidgets import QLabel
                self.assertIn("only add layers from people you trust", window.findChild(QLabel, "caution").text())
                card = window.custom_cards["custom-fox"]
                self.assertEqual(card.title.text(), "Fox")
                self.assertEqual(card.status.text(), "Not downloaded")
                self.assertTrue(card.build.isEnabled())
                self.assertIn("custom-fox", window.rows)
                self.assertTrue(window.rows["custom-fox"].isHidden())
                self.assertTrue(window.no_custom.isHidden())
            finally:
                window.close()

    def test_a_look_up_is_checked_then_saved_and_built(self):
        with TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            root = fox_repository(Path(directory) / "repo")
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                window.custom_address.setText("not an address")
                with patch.object(QMessageBox, "warning") as warning, patch.object(window, "_start") as start:
                    window._look_up()
                warning.assert_called_once()
                start.assert_not_called()

                window.custom_address.setText("https://example.org/someone/fox.git/")
                with patch.object(window, "_start") as start:
                    window._look_up()
                (project,), action = start.call_args.args
                self.assertEqual((project.key, project.repository, action), ("custom-fox", "https://example.org/someone/fox.git", "detect"))

                from sunset_launcher.detect import detect
                found = detect(root, project)
                findings = [Finding("warning", "Something decodes hidden (base64) data: build.sh.")]
                window._job_detected((found, findings, "a" * 40))

                def accept(dialog):
                    # A warning must be acknowledged before Save and build.
                    self.assertFalse(dialog.save_build.isEnabled())
                    dialog.trust.setChecked(True)
                    self.assertTrue(dialog.save_build.isEnabled())
                    dialog.name.setText("Fox Layer")
                    dialog._finish(True)
                    return dialog.result()

                with patch("sunset_launcher.custom_ui.ReviewDialog.exec", accept), patch.object(window, "_install") as install:
                    window._show_detected()
                saved = custom.read(custom.path_for(data, "custom-fox"))
                self.assertEqual(saved.project.name, "Fox Layer")
                self.assertTrue(saved.edited)
                self.assertEqual(saved.detected_revision, "a" * 40)
                self.assertEqual(install.call_args.args[0].key, "custom-fox")
                self.assertEqual(window.custom_cards["custom-fox"].title.text(), "Fox Layer")
                self.assertEqual(window._project("custom-fox").name, "Fox Layer")
                self.assertEqual(window.custom_address.text(), "")
            finally:
                window.close()

    def test_a_look_up_that_is_cancelled_leaves_nothing(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                project = base_project("https://example.org/x/fox")
                window.library.source(project).mkdir(parents=True)
                found = Detection(layer().project, "Rust")
                window._job_detected((found, [], ""))
                with patch("sunset_launcher.custom_ui.ReviewDialog.exec", return_value=QDialog.DialogCode.Rejected):
                    window._show_detected()
                self.assertFalse(window.library.project_dir(project).exists())
                self.assertNotIn("custom-fox", window.custom_cards)
            finally:
                window.close()

    def test_edits_change_the_recipe_for_this_system_and_removal_asks_first(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            custom.save(data, layer())
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                def edit(dialog):
                    dialog.steps.setPlainText("cargo build --release\ncargo run -p xtask -- 'two words'")
                    dialog.artifact.setText("target/release/fox.exe")
                    dialog.command.setText("{artifact} run {game} {options}")
                    dialog._finish(False)
                    return dialog.result()

                with patch("sunset_launcher.custom_ui.ReviewDialog.exec", edit):
                    window._edit_custom(window._project("custom-fox"))
                recipe = custom.read(custom.path_for(data, "custom-fox")).project.recipes[HOST]
                self.assertEqual([step.command for step in recipe.steps],
                                 [("cargo", "build", "--release"), ("cargo", "run", "-p", "xtask", "--", "two words")])
                self.assertEqual(recipe.command, ("{artifact}", "run", "{game}", "{options}"))

                window.library.source(window._project("custom-fox")).mkdir(parents=True)
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                    window._remove_custom("custom-fox")
                self.assertTrue(custom.path_for(data, "custom-fox").exists())
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                    window._remove_custom("custom-fox")
                self.assertFalse(custom.path_for(data, "custom-fox").exists())
                self.assertFalse((data / "projects/custom-fox").exists())
                self.assertNotIn("custom-fox", window.rows)
                self.assertNotIn("custom-fox", window.custom_cards)
                self.assertFalse(window.no_custom.isHidden())
            finally:
                window.close()

    def test_an_incomplete_recipe_is_not_built(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            custom.save(data, layer())
            window = MainWindow(data, scan_runtime=False, check_updates_on_startup=False)
            try:
                def clear(dialog):
                    dialog.artifact.setText("")
                    with patch.object(QMessageBox, "warning") as warning:
                        dialog._finish(True)
                    warning.assert_called_once()
                    return dialog.result()

                with patch("sunset_launcher.custom_ui.ReviewDialog.exec", clear), patch.object(window, "_install") as install:
                    window._edit_custom(window._project("custom-fox"))
                install.assert_not_called()
            finally:
                window.close()


if __name__ == "__main__":
    unittest.main()
