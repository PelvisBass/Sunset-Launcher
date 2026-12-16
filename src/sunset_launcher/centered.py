"""Keep a game's window frameless, 16:9 and centred, through a KWin script that runs while the game does.

Wine cannot place its own windows under Wayland, and larp has no such window mode. KWin (KDE Plasma's window manager)
can do it for X11 and Wayland windows alike, so this is offered on Plasma only.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

# The largest 16:9 window the screen holds. Above the panels while it is the active window only, so other windows can
# come to the front. The game sizes its window a moment after showing it, so it is checked for a few seconds;
# afterwards it is left alone, so it can still be moved, or made full screen with Alt+Enter.
# Under Wayland, Wine takes the missing frame's few pixels off (2560x1440 becomes 2552x1406) and ignores a larger size,
# so the window is centred at the size it really has.
SCRIPT = """
const program = %s;
function take(w) {
    if (!w.normalWindow || String(w.resourceClass).toLowerCase() !== program) return;
    function place() {
        if (w.deleted) return;
        const screen = w.output.geometry;
        const width = Math.min(screen.width, Math.floor(screen.height * 16 / 9));
        const height = Math.min(screen.height, Math.round(width * 9 / 16));
        const now = w.frameGeometry;
        const short = [width - now.width, height - now.height];
        const settled = w.noBorder && short.every(part => part >= 0 && part < 80);
        const size = settled ? [now.width, now.height] : [width, height];
        const x = screen.x + Math.floor((screen.width - size[0]) / 2);
        const y = screen.y + Math.floor((screen.height - size[1]) / 2);
        w.noBorder = true;
        if (now.x !== x || now.y !== y || now.width !== size[0] || now.height !== size[1])
            w.frameGeometry = {x: x, y: y, width: size[0], height: size[1]};
        raise();
    }
    function raise() {
        if (!w.deleted) w.keepAbove = workspace.activeWindow === w;
    }
    // Wine clears the state again as it takes the focus, so it is set once more after that.
    const again = new QTimer();
    again.singleShot = true;
    again.interval = 300;
    again.timeout.connect(raise);
    workspace.windowActivated.connect(() => { raise(); again.start(); });
    place();
    for (const delay of [500, 1000, 2000, 3000, 4000]) {
        const timer = new QTimer();
        timer.singleShot = true;
        timer.interval = delay;
        timer.timeout.connect(place);
        timer.start();
    }
}
workspace.windowAdded.connect(take);
"""
_KWIN = ("busctl", "--user", "call", "org.kde.KWin")


def supported() -> bool:
    desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")
    return sys.platform == "linux" and "KDE" in desktops and shutil.which("busctl") is not None


@contextmanager
def centered_window(program: str, env: dict[str, str], output: Callable[[str], None]) -> Iterator[None]:
    """Place the windows of `program` (the .exe's name) that open inside this block."""
    def call(path: str, interface: str, method: str, *args: str) -> str:
        return subprocess.run(
            (*_KWIN, path, interface, method, *args), env=env, capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()

    name = f"sunset-launcher-{os.getpid()}"
    with tempfile.TemporaryDirectory(prefix="sunset-launcher-") as folder:
        script = Path(folder) / "centered.js"
        script.write_text(SCRIPT % json.dumps(program.lower()), encoding="utf-8")
        loaded = False
        try:
            number = int(call("/Scripting", "org.kde.kwin.Scripting", "loadScript", "ss", str(script), name).split()[-1])
            loaded = number >= 0
            call(f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as error:
            output(f"The window could not be centred, so it opens as a normal one: {error}\n")
        try:
            yield
        finally:
            if loaded:
                try:
                    call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", name)
                except (OSError, subprocess.SubprocessError):
                    pass
