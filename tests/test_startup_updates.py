"""Exercise the automatic update check and its interaction with foreground jobs."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from sunset_launcher.backend import Changes, Library, OperationError, UpdateCheck, recipe_for

from sunset_launcher.ui import MainWindow, available_projects

# A layer this host can build whose upstream is still there.
SAMPLE = next(project for project in available_projects() if not project.upstream_unavailable)


# The sample layers offer NVIDIA's or AMD's files when they build: answered no, as no one is there to answer.
@patch.object(MainWindow, "_agree_to_dlss_files", lambda self, projects: False)
@patch.object(MainWindow, "_agree_to_amd_files", lambda self, projects: False)
@patch.object(MainWindow, "_agree_to_xess_files", lambda self, projects: False)
# A build then fetches the files the layer loads at run time (Microsoft's D3DCompiler): not from a test.
@patch.object(Library, "fetch_layer_files", lambda self, project, runner, **files: None)
class StartupUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["sunset-launcher-tests", "-platform", "offscreen"])

    def wait_for(self, condition):
        loop = QEventLoop()
        poll = QTimer()
        poll.setInterval(10)
        poll.timeout.connect(lambda: loop.quit() if condition() else None)
        watchdog = QTimer()
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(loop.quit)
        poll.start()
        watchdog.start(4000)
        try:
            if not condition():
                loop.exec()
            self.assertTrue(condition(), "The launcher job did not reach the expected state.")
        finally:
            poll.stop()
            watchdog.stop()

    def test_startup_checks_built_projects_once_without_rotating_logs(self):
        # Two layers this host can build whose upstreams are still there.
        first, second, *_ = [project for project in available_projects() if not project.upstream_unavailable]
        latest = "b" * 40
        with TemporaryDirectory() as directory:
            data = Path(directory)
            logs = data / "logs"
            logs.mkdir()
            filenames = {f"20261124-122000-{number:06d}.log" for number in range(2)}
            for name in filenames:
                (logs / name).write_text("Previous job\n", encoding="utf-8")

            def check_project(project, runner):
                if project == second:
                    raise OperationError("Network unavailable")
                return UpdateCheck(latest, "Update available")

            with (
                patch.object(Library, "revision", side_effect=lambda item: "a" * 40 if item in (first, second) else None),
                patch.object(Library, "check_update", side_effect=check_project) as check,
            ):
                window = MainWindow(data, scan_runtime=False)
                try:
                    check.assert_not_called()
                    window.show()
                    self.wait_for(lambda: check.call_count == 2 and window.thread is None)
                    self.assertEqual([call.args[0] for call in check.call_args_list], [first, second])
                    self.assertEqual(window.rows[first.key].status.text(), "Update available")
                    self.assertIn(latest, window.rows[first.key].toolTip())
                    self.assertEqual(window.rows[second.key].status.text(), "Check unavailable")
                    self.assertTrue(window.check_updates.isEnabled())
                    self.assertEqual({path.name for path in logs.iterdir()}, filenames)
                    window.hide()
                    window.show()
                    self.app.processEvents()
                    self.assertEqual(check.call_count, 2)
                finally:
                    window.close()

    def test_focused_build_can_preempt_the_startup_check(self):
        project = SAMPLE
        if recipe_for(project) is None:
            self.skipTest("The fixture requires a supported build platform")
        started = Event()
        cancelled = Event()

        def wait_for_cancellation(item, runner):
            started.set()
            if runner.stopped.wait(2):
                cancelled.set()
            runner.check_cancelled()
            raise OperationError("The startup check was not cancelled")

        with (
            TemporaryDirectory() as directory,
            patch.object(Library, "revision", side_effect=lambda item: "a" * 40 if item == project else None),
            patch.object(Library, "check_update", side_effect=wait_for_cancellation),
            patch.object(Library, "build", return_value="b" * 40) as build,
        ):
            window = MainWindow(Path(directory), scan_runtime=False)
            try:
                window.show()
                self.wait_for(started.is_set)
                self.assertTrue(window.build.isEnabled())
                self.assertFalse(window.check_updates.isEnabled())
                window.build.click()
                self.wait_for(lambda: build.called and window.thread is None)
                self.assertTrue(cancelled.is_set())
                self.assertEqual(build.call_args.args[:2], (project, False))
                self.assertIn("Build finished.", window.console.toPlainText())
            finally:
                window.close()

    def test_startup_measures_shader_caches_after_the_update_check(self):
        # Only installed layers are measured: here, one built project that keeps a shader cache.
        built = next(
            (
                project for project in available_projects()
                if not project.upstream_unavailable and (recipe := recipe_for(project)) and recipe.shader_cache
            ),
            None,
        )
        if built is None:
            self.skipTest("The fixture requires a supported build platform")
        cached = [built]
        order = []

        def check_project(project, runner):
            order.append(("check", project.key))
            return UpdateCheck("a" * 40, "Up to date")

        def measure(project, runner):
            order.append(("scan", project.key))
            return 3 * 1024 * 1024

        with (
            TemporaryDirectory() as directory,
            patch.object(Library, "revision", side_effect=lambda item: "a" * 40 if item == built else None),
            patch.object(Library, "check_update", side_effect=check_project),
            patch.object(Library, "shader_usage", side_effect=measure) as usage,
        ):
            window = MainWindow(Path(directory), scan_runtime=False)
            try:
                window.show()
                self.wait_for(lambda: usage.call_count == len(cached) and window.thread is None)
                self.assertEqual(order[0], ("check", built.key))
                self.assertEqual({key for action, key in order[1:]}, {project.key for project in cached})
                self.assertIn("3", window.shader_cache_size.text())
                self.assertTrue(window.clear_shaders.isEnabled())
                window.measure_shaders.click()
                self.wait_for(lambda: usage.call_count == len(cached) + 1 and window.thread is None)
                window.hide()
                window.show()
                self.app.processEvents()
                self.assertEqual(usage.call_count, len(cached) + 1)
            finally:
                window.close()

    def test_see_changes_interrupts_the_startup_measure_which_then_runs_again(self):
        built = next(
            (
                project for project in available_projects()
                if not project.upstream_unavailable and (recipe := recipe_for(project)) and recipe.shader_cache
            ),
            None,
        )
        if built is None:
            self.skipTest("The fixture requires a supported build platform")
        started = Event()
        measures = []
        changes = Changes("a" * 40, "c" * 40, ("ccccccc  2026-12-01  Dev: Faster shaders",), ("src/a.rs | 2 +-",),
                          "+++ b/src/a.rs\n+fn faster() {}\n")
        shown = []

        def measure(project, runner):
            measures.append(project.key)
            if len(measures) == 1:
                started.set()
                runner.stopped.wait(2)
                runner.check_cancelled()
            return 3 * 1024 * 1024

        with (
            TemporaryDirectory() as directory,
            patch.object(Library, "revision", side_effect=lambda item: "a" * 40 if item == built else None),
            patch.object(Library, "check_update", return_value=UpdateCheck("c" * 40, "Update available")),
            patch.object(Library, "shader_usage", side_effect=measure),
            patch.object(Library, "upstream_changes", lambda library, item, runner: changes),
            patch.object(MainWindow, "_confirm_update", lambda window, item, result, findings: shown.append(item.key)),
        ):
            window = MainWindow(Path(directory), scan_runtime=False)
            try:
                (window.library.source(built) / ".git").mkdir(parents=True)
                window._select(built)
                window.show()
                self.wait_for(started.is_set)
                window._refresh_actions()
                self.assertTrue(window.see_changes.isEnabled())
                window.see_changes.click()
                self.wait_for(lambda: shown and len(measures) == 2 and window.thread is None)
                self.assertEqual(shown, [built.key])
                self.assertIn("3", window.shader_cache_size.text())
            finally:
                window.close()

    def test_close_cancels_startup_check_without_a_prompt(self):
        started = Event()

        def wait_for_cancellation(project, runner):
            started.set()
            runner.stopped.wait(2)
            runner.check_cancelled()
            raise OperationError("The startup check was not cancelled")

        with (
            TemporaryDirectory() as directory,
            patch.object(Library, "revision", side_effect=lambda item: "a" * 40 if item == SAMPLE else None),
            patch.object(Library, "check_update", side_effect=wait_for_cancellation),
            patch.object(QMessageBox, "question") as prompt,
        ):
            window = MainWindow(Path(directory), scan_runtime=False)
            try:
                window.show()
                self.wait_for(started.is_set)
                window.close()
                self.wait_for(lambda: window.thread is None and not window.isVisible())
                prompt.assert_not_called()
            finally:
                window.close()
