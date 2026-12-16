import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from sunset_launcher import centered


class CenteredTests(unittest.TestCase):
    def test_the_script_is_loaded_for_the_run_and_unloaded_after_it(self):
        calls, scripts, said = [], [], []

        def run(command, **_):
            calls.append(command[6])
            if command[6] == "loadScript":
                scripts.append(Path(command[8]).read_text(encoding="utf-8"))
            return subprocess.CompletedProcess(command, 0, "i 7\n", "")

        with patch("sunset_launcher.centered.subprocess.run", side_effect=run):
            with self.assertRaises(RuntimeError), centered.centered_window("larp.exe", {}, said.append):
                self.assertEqual(calls, ["loadScript", "run"])
                raise RuntimeError("the game ended badly")
        self.assertEqual(calls, ["loadScript", "run", "unloadScript"])
        self.assertIn('const program = "larp.exe";', scripts[0])
        self.assertEqual(said, [])

    def test_the_game_still_starts_when_kwin_does_not_answer(self):
        said = []
        with patch("sunset_launcher.centered.subprocess.run", side_effect=subprocess.TimeoutExpired("busctl", 10)):
            with centered.centered_window("larp.exe", {}, said.append):
                said.append("game")
        self.assertIn("could not be centred", said[0])
        self.assertEqual(said[1:], ["game"])

    def test_it_needs_plasma(self):
        with (patch("sunset_launcher.centered.sys.platform", "linux"),
              patch("sunset_launcher.centered.shutil.which", return_value="/usr/bin/busctl")):
            for desktop, expected in (("KDE", True), ("GNOME", False), ("", False)):
                with patch.dict("os.environ", {"XDG_CURRENT_DESKTOP": desktop}):
                    self.assertEqual(centered.supported(), expected)


if __name__ == "__main__":
    unittest.main()
