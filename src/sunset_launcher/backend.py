"""Git, build and launch operations independent of the desktop interface."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event, Lock, Timer

from . import centered, downloads, releases, saves
from .packages import describe_missing
from .catalog import CENTERED, CENTERED_ENV, Project, Recipe, all_projects, launch_settings
from .proton import HDR_ENV, ProtonInstall, prepared_wine_launch, proton_game_path, proton_launch, supports_wayland
from .shader_cache import (
    cache_files, cache_usage, configure_gpu_cache, configure_shader_cache, remove_cache_file, remove_empty_blob_folders,
)
from .sysinfo import card_vendor, cpu_variant, gpu_vendor, process_tree, suspend_processes
from .winsetup import detect as detect_build_tools
from .winsetup import missing as missing_build_tools
from .winsetup import with_tool_folders


class OperationError(RuntimeError):
    pass


class SetupRequired(OperationError):
    pass


class Cancelled(OperationError):
    pass


# The graphics DLLs Proton's prefix setup selects for a game: DXVK and vkd3d-proton, else Wine's own.
PROTON_GRAPHICS_OVERRIDES = "d3d12,d3d12core,dxgi,d3d11,d3d10core,d3d9=n,b"
# Colour and cursor codes some layers' logs print. The activity log shows plain text.
_TERMINAL_CODES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


@dataclass(frozen=True)
class WarmupProgress:
    done: int
    total: int | None
    unit: str
    stage: str = ""


# Victory: "<file>: 812 of 4120 containers (19%), 31 s; ..."
_FILE_PROGRESS = re.compile(r"(?P<stage>.+): (?P<done>\d+) of (?P<total>\d+) (?P<unit>[a-z][a-z ]*?) \(\d+%\)")
# XCL: "  12000/41906 (95 s)"
_TOTAL_PROGRESS = re.compile(r"\s*(?P<done>\d+)/(?P<total>\d+) \(\d+ s\)\s*")
# XCL's opening line: "precompiling 41906 shaders into ..."
_TOTAL_START = re.compile(r"precompiling (?P<total>\d+) shaders\b")
# Cool Fox and its successors: "4000 shaders in the cache, 52 s"
_COUNT_PROGRESS = re.compile(r"(?P<done>\d+) shaders in the cache[,\s]")
# Their `victory warm`: "88629 pipelines known, 0 made before (56280b89f0ca09bd), 0 bad; 88629 to make, 8 processes"
# ("made before by this program (...)" in victory-fork's), then "40 of 88629, 12 s" (victory-fork: "<phase>: 40 of
# 88629, 12 s").
_PIPELINES_START = re.compile(r"\d+ pipelines known, \d+ made before[^;]*?, \d+ bad; (?P<total>\d+) to make\b")
_PIPELINES_PROGRESS = re.compile(r"(?:(?P<stage>[a-z][a-z ]*): )?(?P<done>\d+) of (?P<total>\d+), \d+ s")
# DexNom's `victory warm`: "    12 s  4000 shaders".
_SECONDS_COUNT = re.compile(r"\s*\d+ s {2}(?P<done>\d+) shaders")


def parse_warmup_progress(line: str) -> WarmupProgress | None:
    """Read one line of upstream warm-up output."""
    line = line.strip("\r\n")
    if match := _TOTAL_START.match(line):
        return WarmupProgress(0, int(match["total"]), "shaders")
    if match := _PIPELINES_START.match(line):
        return WarmupProgress(0, int(match["total"]), "pipelines", "pipelines")
    if match := _PIPELINES_PROGRESS.fullmatch(line):
        stage = match["stage"] or "pipelines"
        return WarmupProgress(int(match["done"]), int(match["total"]), "shaders" if "shader" in stage else "pipelines", stage)
    if match := _TOTAL_PROGRESS.fullmatch(line):
        return WarmupProgress(int(match["done"]), int(match["total"]), "shaders")
    if match := _FILE_PROGRESS.match(line):
        return WarmupProgress(
            # Proton runs print Windows paths, so split on either separator.
            int(match["done"]), int(match["total"]), match["unit"], re.split(r"[\\/]", match["stage"].strip())[-1],
        )
    if match := _COUNT_PROGRESS.match(line) or _SECONDS_COUNT.fullmatch(line):
        return WarmupProgress(int(match["done"]), None, "shaders")
    return None


@dataclass(frozen=True)
class UpdateCheck:
    revision: str
    status: str


@dataclass(frozen=True)
class Changes:
    """What an update would bring: upstream's commits since the build, the files they change, and their diff."""

    current: str
    latest: str
    commits: tuple[str, ...]
    files: tuple[str, ...]
    diff: str
    # More commits than are listed.
    more: int = 0
    # The diff was longer than DIFF_LIMIT, so only its start was read for warning signs.
    truncated: bool = False


# The most of a diff read for warning signs: past it, the rest goes unread (the files list still shows it all).
DIFF_LIMIT = 8 * 1024 * 1024
COMMITS_SHOWN = 200


def host_environment(env: dict[str, str] | None = None) -> dict[str, str]:
    """Keep the frozen Qt and Python libraries out of external tools' environment."""
    result = dict(os.environ if env is None else env)
    if not getattr(sys, "frozen", False):
        return with_tool_folders(result) if sys.platform == "win32" else result
    if sys.platform == "win32":
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            for name in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH", "PATH"):
                paths = result.get(name, "").split(os.pathsep)
                external = [path for path in paths if path and not _inside(path, bundle)]
                if external:
                    result[name] = os.pathsep.join(external)
                else:
                    result.pop(name, None)
        return with_tool_folders(result)
    if sys.platform != "linux":
        return result
    original = result.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        result.pop("LD_LIBRARY_PATH", None)
    else:
        result["LD_LIBRARY_PATH"] = original

    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        for name in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH"):
            paths = result.get(name, "").split(os.pathsep)
            external = [path for path in paths if path and not Path(path).is_relative_to(bundle)]
            if external:
                result[name] = os.pathsep.join(external)
            else:
                result.pop(name, None)

    paths = result.get("PATH", os.defpath).split(os.pathsep)
    cargo_home = Path(result.get("CARGO_HOME") or Path.home() / ".cargo").expanduser()
    for directory in (cargo_home / "bin", Path.home() / ".local/bin"):
        if directory.is_dir() and str(directory) not in paths:
            paths.append(str(directory))
    result["PATH"] = os.pathsep.join(paths)
    return result


def _inside(path: str, folder: str) -> bool:
    try:
        return Path(path).resolve().is_relative_to(Path(folder).resolve())
    except OSError:
        return False


def host_python() -> str | None:
    if not getattr(sys, "frozen", False):
        return sys.executable
    path = host_environment().get("PATH")
    return shutil.which("python3", path=path) or shutil.which("python", path=path)


_ENV_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", re.DOTALL)


def split_windows_options(text: str) -> list[str]:
    """Split on whitespace and remove quotes anywhere in a token, keeping backslashes for Windows paths."""
    tokens: list[str] = []
    current: list[str] = []
    quote = ""
    started = False
    for character in text:
        if quote:
            if character == quote:
                quote = ""
            else:
                current.append(character)
        elif character in "\"'":
            quote, started = character, True
        elif character.isspace():
            if started:
                tokens.append("".join(current))
                current, started = [], False
        else:
            current.append(character)
            started = True
    if quote:
        raise ValueError("No closing quotation")
    if started:
        tokens.append("".join(current))
    return tokens


def parse_launch_options(text: str) -> tuple[dict[str, str], list[str]]:
    """Split Steam-style launch options into leading VAR=value settings and arguments."""
    try:
        # POSIX escapes would drop the backslashes in Windows paths.
        tokens = split_windows_options(text) if os.name == "nt" else shlex.split(text)
    except ValueError as error:
        raise OperationError(f"Check the launch options: {error}.") from error
    environment: dict[str, str] = {}
    while tokens and (match := _ENV_ASSIGNMENT.fullmatch(tokens[0])):
        environment[match[1]] = match[2]
        tokens.pop(0)
    return environment, tokens


def expand_command(command: Sequence[str], values: dict[str, str], options: Sequence[str] = ()) -> list[str]:
    try:
        result = []
        for part in command:
            if part == "{options}":
                result.extend(options)
            else:
                result.append(part.format_map(values))
        return result
    except KeyError as error:
        if error.args == ("python",):
            raise SetupRequired("Python 3.10 or newer with venv support is needed for this project. " + describe_missing(["python3"])) from error
        raise


class Runner:
    def __init__(self, output: Callable[[str], None]):
        self.output = output
        self.stopped = Event()
        self._lock = Lock()
        self._process: subprocess.Popen | None = None
        self._kill_timer: Timer | None = None
        self.paused = False
        self._suspended: list[int] = []

    @property
    def pid(self) -> int | None:
        """The running command's process ID, which also leads its process group on Linux."""
        process = self._process
        return process.pid if process is not None else None

    def check_cancelled(self) -> None:
        if self.stopped.is_set():
            raise Cancelled("Stopped by user.")

    def cancel(self) -> None:
        self.stopped.set()
        with self._lock:
            if self._process is not None:
                if self.paused:
                    # A paused process would hold a stop request until it ran again.
                    self._suspend(self._process, False)
                self._stop(self._process)

    def pause(self) -> bool:
        """Freeze the running command and everything it started. Returns whether there was one to pause."""
        with self._lock:
            if self._process is None or self.paused or self.stopped.is_set():
                return False
            self._suspend(self._process, True)
            return True

    def resume(self) -> bool:
        with self._lock:
            if self._process is None or not self.paused:
                return False
            self._suspend(self._process, False)
            return True

    def _suspend(self, process: subprocess.Popen, suspend: bool) -> None:
        if suspend:
            # Twice: a process started while the first pass ran is caught by the second. Each process is
            # suspended once, since Windows would need a resume for every suspend.
            for _ in range(2):
                fresh = [pid for pid in process_tree(process.pid) if pid not in self._suspended]
                self._suspended.extend(suspend_processes(fresh, True))
        else:
            # Children first, so a parent that wakes finds its children running.
            suspend_processes(list(reversed(self._suspended)), False)
            self._suspended = []
        self.paused = suspend

    def _stop(self, process: subprocess.Popen) -> None:
        if self._kill_timer is not None:
            return
        if os.name == "nt":
            try:
                subprocess.Popen(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except OSError:
                process.kill()
            return
        self._signal_group(process.pid, signal.SIGINT)
        self._kill_timer = Timer(4, self._signal_group, args=(process.pid, signal.SIGKILL))
        self._kill_timer.daemon = True
        self._kill_timer.start()

    @staticmethod
    def _signal_group(pid: int, sig: int) -> None:
        with suppress(ProcessLookupError):
            os.killpg(pid, sig)

    def run(
        self,
        command: Sequence[str],
        cwd: Path,
        *,
        env: dict[str, str] | None = None,
        capture: bool = False,
        timeout: float | None = None,
    ) -> str:
        self.check_cancelled()
        display = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        self.output(f"$ {display}\n")
        options = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
            if os.name == "nt" else {"start_new_session": True}
        )
        name = Path(command[0]).name if command else ""
        environment = host_environment(env)
        if os.name == "nt" and command and not os.path.dirname(command[0]):
            # Windows looks up a bare program name on the launcher's own PATH, not the one passed here.
            found = shutil.which(command[0], path=environment.get("PATH"))
            if found:
                command = (found, *command[1:])
        try:
            process = subprocess.Popen(
                command, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", **options,
            )
        except OSError as error:
            raise OperationError(f"Could not start {command[0]}: {error}") from error
        with self._lock:
            self._process = process
            if self.stopped.is_set():
                self._stop(process)
        timed_out = False

        def expire() -> None:
            nonlocal timed_out
            with self._lock:
                if self._process is process:
                    timed_out = True
                    self._stop(process)

        timeout_timer = None
        if timeout is not None:
            timeout_timer = Timer(timeout, expire)
            timeout_timer.daemon = True
            timeout_timer.start()
        captured = []
        try:
            assert process.stdout is not None
            with process.stdout:
                for line in process.stdout:
                    line = _TERMINAL_CODES.sub("", line)
                    self.output(line)
                    if capture:
                        captured.append(line)
            code = process.wait()
        finally:
            with self._lock:
                self._process = None
                self.paused = False
                self._suspended = []
                if timeout_timer is not None:
                    timeout_timer.cancel()
                if self._kill_timer is not None:
                    self._kill_timer.cancel()
                    self._kill_timer = None
        self.check_cancelled()
        if timed_out:
            raise OperationError(f"{name} timed out after {timeout:g} seconds.")
        if code:
            raise OperationError(f"{name} exited with code {code}. See the activity log for details.")
        return "".join(captured).strip()


def artifact_path(source: Path, artifact: str) -> Path:
    """The program a recipe builds. A custom layer's may be a pattern (build/**/name.exe): the newest match."""
    if not any(mark in artifact for mark in "*?["):
        return source / artifact
    try:
        matches = [path for path in source.glob(artifact) if path.is_file()]
    except (OSError, ValueError):
        matches = []
    if not matches:
        return source / artifact.split("*", 1)[0].rstrip("/") / Path(artifact).name.replace("*", "_")
    return max(matches, key=lambda path: path.stat().st_mtime_ns)


def recipe_for(project: Project) -> Recipe | None:
    platform = "windows" if sys.platform == "win32" else sys.platform
    return project.recipes.get(platform)


# Top-level folders of an extracted zip that are never imported: Git's own, and build outputs of an earlier compile.
MIRROR_SKIPPED = frozenset({".git", "target"})


def _copy_tree(source: Path, destination: Path, runner: Runner) -> set[str]:
    """Copy source's files over destination's; returns their paths, relative and with / between parts. Links are skipped."""
    copied: set[str] = set()
    for root, folders, files in os.walk(source):
        runner.check_cancelled()
        here = Path(root)
        relative = here.relative_to(source)
        folders[:] = [
            name for name in folders
            if not (here / name).is_symlink() and not (relative == Path(".") and name in MIRROR_SKIPPED)
        ]
        (destination / relative).mkdir(exist_ok=True)
        for name in files:
            if not (here / name).is_symlink():
                shutil.copy2(here / name, destination / relative / name)
                copied.add((relative / name).as_posix())
    return copied


class Library:
    def __init__(self, data: Path):
        self.data = data
        # Parsed build records by path, with the record's and the artifact's stat when read: the UI asks for every
        # layer's revision on each refresh, and a record only changes when a build or delete writes it.
        self._records: dict[Path, tuple[tuple[int, int, int, int], str | None]] = {}

    def project_dir(self, project: Project) -> Path:
        return self.data / "projects" / project.key

    def _layer_path(self, project: Project, directory: str) -> Path:
        """A recipe's folder: "{repo}/..." in the checkout, otherwise under the project's runtime folder."""
        if directory.startswith("{repo}"):
            return self.source(project) / directory.removeprefix("{repo}").lstrip("/")
        return self.project_dir(project) / "runtime" / directory

    # --- Saves ---------------------------------------------------------------------------------------------------

    def save_data(self, project: Project) -> Path | None:
        """Where the layer keeps its titles' data (`<title id>/saves`), or None for a layer whose saves are not known."""
        recipe = recipe_for(project)
        if recipe is None:
            return None
        directory = recipe.saves_dir or next(
            (folder for variable, folder in recipe.launch_paths if variable.endswith("_DATA_DIR")), "")
        return self._layer_path(project, directory) if directory else None

    def save_backups(self, project: Project, title: str) -> Path:
        return self.data / "saves" / "backups" / project.key / title.upper()

    def shares_file(self) -> Path:
        return self.data / "saves" / "sharing.json"

    def share_saves(self, title: str, layers: list[Project], source: Project) -> None:
        """Share a title's save between layers, starting from `source`'s: it is copied into every other one (each
        backed up first)."""
        title = title.upper()
        source_data = self.save_data(source)
        if source_data is None or not saves.fingerprint(source_data / title):
            raise saves.SaveError(f"{source.name} has no save for {title} to share.")
        files = saves.read_folder(source_data / title)
        shares = saves.load_shares(self.shares_file())
        share = saves.Share(layers=[project.key for project in layers])
        for project in layers:
            data = self.save_data(project)
            if data is None:
                raise saves.SaveError(f"Where {project.name} keeps its saves is not known.")
            if project.key != source.key:
                saves.replace(data / title, files, self.save_backups(project, title), f"before {source.name}'s save")
            share.records[project.key] = saves.fingerprint(data / title)
        share.current = share.records[source.key]
        shares[title] = share
        saves.save_shares(self.shares_file(), shares)

    def stop_sharing(self, title: str) -> None:
        shares = saves.load_shares(self.shares_file())
        if shares.pop(title.upper(), None) is not None:
            saves.save_shares(self.shares_file(), shares)

    def sync_saves(self, project: Project, projects: tuple[Project, ...], runner: Runner) -> None:
        """Before a launch: bring in the save of each title the layer shares, from the one layer whose save changed
        since. When more than one did, nothing is copied: the conflict waits for a choice on the Saves page."""
        path = self.shares_file()
        shares = saves.load_shares(path)
        if not any(project.key in share.layers for share in shares.values()):
            return
        known = {item.key: item for item in projects}
        for title, share in shares.items():
            if project.key not in share.layers:
                continue
            folders = {key: data / title for key in share.layers
                       if key in known and (data := self.save_data(known[key])) is not None}
            if project.key not in folders:
                continue
            prints = {key: saves.fingerprint(folder) for key, folder in folders.items()}
            changed = [key for key in folders if prints[key] != share.records.get(key, "")]
            if len(changed) > 1:
                share.conflict = changed
            elif changed:
                source = changed[0]
                share.current, share.records[source], share.conflict = prints[source], prints[source], []
            if share.conflict:
                names = " and ".join(known[key].name for key in share.conflict)
                runner.output(f"Shared save {title}: {names} were both played since they last shared it, so "
                              "neither was copied. Pick the one to keep on the Saves page.\n")
                continue
            if not share.current or prints[project.key] == share.current:
                continue
            holder = next((key for key in folders if prints[key] == share.current), None)
            if holder is None:
                runner.output(f"Shared save {title}: the shared save is no longer in any layer; {project.name} keeps "
                              "its own.\n")
                continue
            backup = saves.replace(folders[project.key], saves.read_folder(folders[holder]),
                                   self.save_backups(project, title), f"before {known[holder].name}'s save")
            share.records[project.key] = saves.fingerprint(folders[project.key])
            runner.output(f"Shared save {title}: brought in {known[holder].name}'s save"
                          + (f" (the one it replaced is in {backup})" if backup else "") + ".\n")
        saves.save_shares(path, shares)

    def source(self, project: Project) -> Path:
        return self.project_dir(project) / "source"

    def prefix(self, project: Project) -> Path:
        return self.project_dir(project) / "compatdata"

    def _record_path(self, project: Project) -> Path:
        return self.project_dir(project) / "build.json"

    def _artifact(self, project: Project, recipe: Recipe) -> Path:
        return artifact_path(self.source(project), recipe.artifact)

    def has_build_record(self, project: Project) -> bool:
        return self._record_path(project).is_file()

    def _build_file(self, path: Path) -> os.stat_result | None:
        """Check the file and each launcher-managed parent without following links."""
        parts = path.relative_to(self.data).parts
        if not parts or ".." in parts:
            return None
        current = self.data
        try:
            for part in parts:
                parent = current.lstat()
                if not stat.S_ISDIR(parent.st_mode) or getattr(parent, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    return None
                current /= part
            info = current.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return info
        return None

    @staticmethod
    def _digest(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def delete_build(self, project: Project, runner: Runner) -> None:
        recipe = self._require_recipe(project)
        record = self._record_path(project)
        recorded_at = self._build_file(record)
        if recorded_at is None:
            raise OperationError("No safe build record was found for this project.")
        info = json.loads(record.read_text(encoding="utf-8"))
        if not isinstance(info, dict) or info.get("artifact") != recipe.artifact or not isinstance(info.get("revision"), str):
            raise OperationError("The build record does not match this project's recipe.")
        outputs = info.get("outputs")
        if "outputs" in info and (not isinstance(outputs, dict) or not isinstance(outputs.get(recipe.artifact), str)):
            raise OperationError("The build record has an invalid output list.")

        # Older records identify only the executable. Keep files changed since that build.
        names = (recipe.artifact,) if outputs is None else (recipe.artifact, *recipe.companion_outputs)
        for name in names:
            if outputs is not None and name not in outputs:
                continue
            runner.check_cancelled()
            path = artifact_path(self.source(project), name)
            if (project.custom or project.bundle) and path.is_relative_to(self.source(project)) and runner.run(
                ("git", "ls-files", "--", path.relative_to(self.source(project)).as_posix()), self.source(project),
                capture=True,
            ):
                # The repository's own file (a layer that comes built): only the record goes.
                continue
            file = self._build_file(path)
            if file is None:
                runner.output(f"Skipped missing or linked output {name}.\n")
                continue
            unchanged = (
                max(file.st_mtime_ns, file.st_ctime_ns) <= recorded_at.st_mtime_ns
                if outputs is None else self._digest(path) == outputs[name]
            )
            current = self._build_file(path)
            if not unchanged or current is None or (current.st_mtime_ns, current.st_ctime_ns, current.st_ino) != (
                file.st_mtime_ns, file.st_ctime_ns, file.st_ino,
            ):
                runner.output(f"Kept changed output {name}.\n")
                continue
            path.unlink()
            runner.output(f"Deleted {name}.\n")
        record.unlink()

    def revision(self, project: Project) -> str | None:
        recipe = recipe_for(project)
        if recipe is None:
            return None
        record = self._record_path(project)
        try:
            artifact, written = self._artifact(project, recipe).stat(), record.stat()
        except OSError:
            return None
        if not stat.S_ISREG(artifact.st_mode):
            return None
        key = (artifact.st_mtime_ns, written.st_mtime_ns, written.st_size, written.st_ino)
        cached = self._records.get(record)
        if cached is not None and cached[0] == key:
            return cached[1]
        revision = None
        try:
            info = json.loads(record.read_text(encoding="utf-8"))
            if info["artifact"] == recipe.artifact and isinstance(info["revision"], str):
                revision = info["revision"]
        except (OSError, ValueError, TypeError, KeyError):
            pass
        self._records[record] = (key, revision)
        return revision

    def check_update(self, project: Project, runner: Runner) -> UpdateCheck:
        if project.upstream_unavailable:
            raise OperationError(project.upstream_unavailable)
        built = self.revision(project)
        if built is None:
            raise OperationError("Build this project before checking for updates.")
        if project.release is not None:
            asset = self._latest_release(project)
            installed = self.release_tag(project)
            return UpdateCheck(asset.tag, "Up to date" if installed == asset.tag else "Update available")
        if project.bundle:
            raise OperationError(f"{project.name} has no upstream to check. Import a newer {project.bundle_name} zip instead.")
        source = self.source(project)
        if not (source / ".git").exists():
            raise OperationError("The project's Git checkout could not be found.")
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
        if not shutil.which("git", path=host_environment(env).get("PATH")):
            raise SetupRequired("Git is needed to check for updates. " + describe_missing(["git"]))

        def git(*args: str, timeout: float | None = None) -> str:
            return runner.run(("git", *args), source, env=env, capture=True, timeout=timeout)

        origin = self._origin(git)
        if not origin:
            # Imported from a zip: its next build moves it to the repository's history, whatever the tip is.
            output = git("ls-remote", "--quiet", "--exit-code", "--", project.repository, "HEAD", timeout=15)
            return UpdateCheck(output.split("\t", 1)[0].strip(), "Update available")
        self._check_origin(project, origin, git, runner)
        try:
            branch = git("symbolic-ref", "--quiet", "HEAD")
        except Cancelled:
            raise
        except OperationError as error:
            raise OperationError("Switch the checkout to an upstream-tracking branch and try again.") from error
        tracking = git("for-each-ref", "--format=%(upstream:remotename)%09%(upstream:remoteref)", branch)
        remote_name, _, ref = tracking.partition("\t")
        if remote_name != "origin" or not ref.startswith("refs/heads/"):
            raise OperationError("The current branch does not track a branch on origin.")

        output = git("ls-remote", "--quiet", "--exit-code", "--refs", "--", "origin", ref, timeout=15)
        revision = next((sha for sha, _, name in (line.partition("\t") for line in output.splitlines()) if name == ref), "")
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision):
            raise OperationError("Git did not report a commit for the tracked branch.")
        if built == revision:
            return UpdateCheck(revision, "Up to date")

        # An unseen tip cannot be classified locally without fetching Git objects.
        try:
            git("rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}")
        except Cancelled:
            raise
        except OperationError:
            return UpdateCheck(revision, "Update available")
        ahead, behind = map(int, git("rev-list", "--left-right", "--count", f"{built}...{revision}").split())
        if ahead and behind:
            restarted = self._history_restarted(lambda *args, capture=True: git(*args))
            return UpdateCheck(revision, "Update available" if restarted else "Upstream diverged")
        status = "Local build ahead" if ahead else "Update available"
        return UpdateCheck(revision, status)

    @staticmethod
    def _origin(git: Callable[..., str]) -> str:
        """The checkout's origin, or "" for one with none (imported from a zip before its layer had a repository)."""
        try:
            return git("config", "--get", "remote.origin.url").strip()
        except Cancelled:
            raise
        except OperationError:
            return ""

    def _check_origin(self, project: Project, origin: str, git: Callable[..., str], runner: Runner) -> None:
        """Accept the catalog's origin, and move a checkout from an earlier upstream address to it."""
        if self._matches_origin(origin, project.repository):
            return
        if not origin:
            runner.output(f"{project.name} now comes from {project.repository}. Adding it to the imported checkout.\n")
            git("remote", "add", "origin", project.repository)
            return
        if any(self._matches_origin(origin, previous) for previous in project.previous_repositories):
            runner.output(f"{project.name} moved to {project.repository}. Updating the checkout's origin.\n")
            git("remote", "set-url", "origin", project.repository)
            return
        raise OperationError(f"The checkout's origin differs from the catalog: {origin}")

    def _moved(self, project: Project, origin: str) -> bool:
        """The checkout still points at one of the project's earlier upstream addresses."""
        return not self._matches_origin(origin, project.repository) and any(
            self._matches_origin(origin, previous) for previous in project.previous_repositories
        )

    @staticmethod
    def _follow_new_upstream(git: Callable[..., str], runner: Runner) -> None:
        """Put the checkout on the new upstream's default branch: a moved project may start a new history, which a
        fast-forward cannot reach. The tracked files are clean (checked before); untracked ones, build output among
        them, stay; the old commits stay in the reflog."""
        git("remote", "set-head", "origin", "--auto")
        remote_head = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", capture=True).strip()
        branch = remote_head.split("/", 1)[1]
        runner.output(f"Switching the checkout to {remote_head}…\n")
        git("checkout", "-B", branch, remote_head)
        git("branch", f"--set-upstream-to={remote_head}", branch)

    @staticmethod
    def _history_restarted(git: Callable[..., str]) -> bool:
        """Upstream rewrote its branch (a team that publishes each release as a fresh history) and the checkout only
        has commits upstream once published, by the record Git keeps of the branch's earlier tips: nothing of the
        user's is lost by moving to the new one, which a fast-forward cannot reach."""
        head = git("rev-parse", "HEAD", capture=True).strip()
        try:
            if git("merge-base", "HEAD", "@{upstream}", capture=True).strip() == head:
                return False
        except Cancelled:
            raise
        except OperationError:
            pass  # No common commit at all.
        try:
            return git("merge-base", "--fork-point", "@{upstream}", "HEAD", capture=True).strip() == head
        except Cancelled:
            raise
        except OperationError:
            return False

    @staticmethod
    def _matches_origin(origin: str, repository: str) -> bool:
        return origin.rstrip("/").removesuffix(".git").casefold() == repository.rstrip("/").removesuffix(".git").casefold()

    def _values(self, project: Project, recipe: Recipe) -> dict[str, str]:
        venv = self.project_dir(project) / "venv"
        venv_python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        values = {
            "repo": str(self.source(project)),
            "artifact": str(self._artifact(project, recipe)),
            "venv": str(venv),
            "venv_python": str(venv_python),
        }
        if python := host_python():
            values["python"] = python
        return values

    @staticmethod
    def _require_recipe(project: Project) -> Recipe:
        recipe = recipe_for(project)
        if recipe is None:
            raise OperationError(f"{project.name} has no recipe for this operating system.")
        return recipe

    def _build_environment(self) -> dict[str, str]:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "CARGO_TERM_COLOR": "never"}
        if sys.platform != "linux":
            return env
        tools = self.data / "build-tools"
        cargo = tools / "cargo"
        sdk_cache = tools / "xwin"
        if (cargo / "bin/rustup").is_file():
            env.update(CARGO_HOME=str(cargo), RUSTUP_HOME=str(tools / "rustup"))
            # Use the repository's pin, or the launcher-local default.
            env.pop("RUSTUP_TOOLCHAIN", None)
        if sdk_cache.is_dir():
            env.setdefault("XWIN_CACHE_DIR", str(sdk_cache))
            env.setdefault("XWIN_ARCH", "x86_64")
        if (sdk_cache / "xwin/sdk/include/um/windows.h").is_file():
            env.setdefault("XWIN_SDK_ROOT", str(sdk_cache / "xwin"))
        extra = [directory for directory in (cargo / "bin", tools / "mingw/usr/bin", tools / "dxc/bin") if directory.is_dir()]
        if extra:
            env["PATH"] = os.pathsep.join([*map(str, extra), env.get("PATH", os.defpath)])
        return env

    def _case_headers(self, project: Project, env: dict[str, str], runner: Runner) -> None:
        """For a cross-build: C and C++ code written on Windows names SDK headers in any case (`<Intsafe.h>` for
        intsafe.h), which Linux's file names do not forgive. Each such name the checkout includes gets a header of
        that name in a folder of the layer's own that includes the SDK's, named to clang-cl in INCLUDE."""
        cache = Path(env.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        root = Path(env.get("XWIN_SDK_ROOT") or Path(env.get("XWIN_CACHE_DIR", cache / "cargo-xwin")) / "xwin")
        roots = [root / "crt/include", *(root / "sdk/include").glob("*")]
        known: dict[str, str] = {}
        exact: set[str] = set()
        for folder in roots:
            if not folder.is_dir():
                continue
            for header in folder.rglob("*"):
                if header.is_file():
                    name = header.relative_to(folder).as_posix()
                    exact.add(name)
                    known.setdefault(name.lower(), name)
        folder = self.project_dir(project) / "case-headers"
        shutil.rmtree(folder, ignore_errors=True)
        if not known:
            return
        wanted: set[str] = set()
        pattern = re.compile(rb'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.MULTILINE)
        for current, folders, files in os.walk(self.source(project)):
            folders[:] = [name for name in folders if name not in (".git", "target", "node_modules")]
            for name in files:
                if name.lower().endswith((".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".inl")):
                    with suppress(OSError):
                        wanted.update(match.decode("utf-8", "replace").replace("\\", "/")
                                      for match in pattern.findall((Path(current) / name).read_bytes()))
        made = []
        for name in sorted(wanted):
            if name in exact or ".." in name.split("/") or name.startswith("/"):
                continue
            actual = known.get(name.lower())
            if actual is None:
                continue
            shim = folder / name
            shim.parent.mkdir(parents=True, exist_ok=True)
            shim.write_text(f"#include <{actual}>\n", encoding="utf-8")
            made.append(f"{name} for {actual}")
        if made:
            runner.output(f"Headers named in another case than the Windows SDK's: {', '.join(made)}.\n")
            env["INCLUDE"] = ";".join(filter(None, (str(folder), env.get("INCLUDE"))))

    def _provide_dxc(self, recipe: Recipe, env: dict[str, str], runner: Runner) -> None:
        """On Windows, name a current dxc in DXC for a build that compiles shaders with it, unless DXC names one
        already. A Windows SDK's own dxc can be too old for the source: before 1.6 it has no HLSL 2021."""
        if not recipe.needs_dxc or sys.platform != "win32" or env.get("DXC"):
            return
        if self._fetch(downloads.DXC, runner, timeout=120):
            env["DXC"] = str(downloads.folder(downloads.DXC, self.downloads_root()) / "dxc.exe")

    def _check_tools(self, project: Project, recipe: Recipe, env: dict[str, str]) -> None:
        path = host_environment(env).get("PATH")
        missing = [tool for tool in ("git", *recipe.dependencies) if not shutil.which(tool, path=path)]
        if recipe.rust_target and not shutil.which(env.get("RUSTC", "rustc"), path=path):
            missing.append("rustc")
        if recipe.rust_target == "x86_64-pc-windows-gnu":
            key = "CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER"
            if key not in env and shutil.which("x86_64-w64-mingw32-gcc-posix", path=path):
                env[key] = "x86_64-w64-mingw32-gcc-posix"
            if not shutil.which(env.get(key, "x86_64-w64-mingw32-gcc"), path=path):
                missing.append("MinGW-w64 POSIX linker")
        if recipe.needs_dxc:
            dxc = env.get("DXC")
            staged = self.source(project) / "build/d3d12-smoke/toolchain/bin" / ("dxc.exe" if os.name == "nt" else "dxc")
            staged_available = staged.is_file() and os.access(staged, os.X_OK)
            if not shutil.which(os.path.expanduser(dxc or "dxc"), path=path) and (dxc or not staged_available):
                missing.append("DirectX Shader Compiler (dxc or DXC)")
        if recipe.needs_xwin_sdk:
            cache = Path(env.get("XDG_CACHE_HOME", Path.home() / ".cache"))
            sdk = Path(env.get("XWIN_SDK_ROOT", str(cache / "cargo-xwin/xwin"))).expanduser()
            if not (sdk / "sdk/include/um/windows.h").is_file():
                missing.append("Windows SDK/CRT cache (cargo xwin cache xwin --xwin-arch x86_64)")
        if sys.platform == "win32":
            # Cargo's MSVC targets link with Visual Studio's tools. Without them a build fails deep in a crate.
            tools = {tool.key: tool for tool in missing_build_tools(detect_build_tools(env))}
            missing = [
                tools["git"].name if tool == "git" and "git" in tools else
                tools["rust"].name if tool == "cargo" and "rust" in tools else tool
                for tool in missing
            ]
            if "cargo" in recipe.dependencies and "msvc" in tools:
                missing.append(tools["msvc"].name)
            if missing:
                raise SetupRequired(
                    describe_missing(missing)
                    + "\nOr choose Install missing tools under Build tools on the Install page."
                )
        if missing:
            raise SetupRequired(describe_missing(missing))

    @staticmethod
    def bundle_root(project: Project, folder: Path) -> Path | None:
        """The layer's folder in an extracted zip: in the folder chosen, beside it (another layer's folder of the same
        zip), or the folder itself when the layer has a marker of its own. The folder's name is matched whatever its
        case: larp's Linux zips hold Larp/."""

        def named(parent: Path) -> list[Path]:
            exact = parent / project.bundle
            try:
                others = sorted(child for child in parent.iterdir()
                                if child.name.lower() == project.bundle.lower() and child != exact)
            except OSError:
                others = []
            return [exact, *others]

        candidates = [*named(folder), *named(folder.parent)]
        if project.bundle_marker != "Cargo.toml":
            candidates.insert(0, folder)
        return next((candidate for candidate in candidates if (candidate / project.bundle_marker).is_file()), None)

    def import_bundle(self, project: Project, folder: Path, runner: Runner) -> bool:
        """Mirror the layer's folder from an extracted zip into its checkout and commit it. False: nothing changed."""
        root = self.bundle_root(project, folder)
        if root is None:
            raise OperationError(
                f"{folder} has no {project.bundle} folder with {project.bundle_marker} in it. Choose the folder the "
                f"{project.bundle_name} zip was extracted to."
            )
        changed = self._import_root(project, root, runner, f"the {project.bundle_name} zip")
        # A zip chosen by hand is no release the launcher knows of.
        self._release_record(project).unlink(missing_ok=True)
        return changed

    def _release_record(self, project: Project) -> Path:
        return self.project_dir(project) / "release.json"

    def release_tag(self, project: Project) -> str:
        """The release the layer's checkout was downloaded from; "" when it was imported by hand or is not there."""
        try:
            info = json.loads(self._release_record(project).read_text(encoding="utf-8"))
            return str(info["tag"]) if isinstance(info, dict) and (self.source(project) / ".git").exists() else ""
        except (OSError, ValueError, KeyError):
            return ""

    def _latest_release(self, project: Project) -> releases.Asset:
        assert project.release is not None
        try:
            return releases.latest(project.release, card_vendor())
        except releases.ReleaseError as error:
            raise OperationError(str(error)) from error

    def download_release(self, project: Project, runner: Runner) -> bool:
        """Download the layer's newest release and import its folder, unless the checkout already holds it.
        False: it already did."""
        assert project.release is not None
        runner.output(f"Looking up {project.release.repository}'s newest release…\n")
        asset = self._latest_release(project)
        runner.output(f"Newest: {asset.title} ({asset.tag}{', pre-release' if asset.prerelease else ''}), {asset.name}.\n")
        if self.release_tag(project) == asset.tag:
            runner.output("The checkout already holds it.\n")
            return False
        work = self.project_dir(project)
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".release-", dir=work) as folder:
            try:
                path = releases.download(asset, Path(folder) / "zip", runner.output, runner.check_cancelled)
                runner.output("Unpacking…\n")
                unpacked = Path(folder) / "unpacked"
                unpacked.mkdir()
                releases.unpack(path, unpacked)
                path.unlink()
            except releases.ReleaseError as error:
                raise OperationError(str(error)) from error
            root = releases.layer_root(unpacked, project.bundle_marker)
            if root is None:
                raise OperationError(f"{asset.name} has no one folder with {project.bundle_marker} in it. The release's "
                                     "layout may have changed.")
            changed = self._import_root(project, root, runner, f"{asset.name} ({asset.tag})")
        temporary = self._release_record(project).with_suffix(".tmp")
        temporary.write_text(json.dumps({"tag": asset.tag, "asset": asset.name, "sha256": asset.sha256}), encoding="utf-8")
        temporary.replace(self._release_record(project))
        return changed

    def _import_root(self, project: Project, root: Path, runner: Runner, origin: str) -> bool:
        """Mirror a layer's folder into its checkout and commit it. False: nothing changed."""
        env = {**self._build_environment(), "GIT_TERMINAL_PROMPT": "0"}
        if not shutil.which("git", path=host_environment(env).get("PATH")):
            raise SetupRequired(f"Git is needed to import {project.name}. " + describe_missing(["git"]))
        source = self.source(project)
        if source.exists() and not (source / ".git").exists():
            raise OperationError(f"The source folder is not a Git checkout: {source}")

        def git(*args: str, capture: bool = False) -> str:
            return runner.run(("git", *args), source, env=env, capture=capture)

        runner.output(f"Importing {project.name} from {origin}…\n")
        source.mkdir(parents=True, exist_ok=True)
        if not (source / ".git").exists():
            git("init", "--quiet")
        copied = _copy_tree(root, source, runner)
        # Files an earlier zip had and this one does not. Untracked files, such as build outputs, stay.
        for name in git("ls-files", "-z", capture=True).split("\0"):
            if name and name not in copied:
                (source / name).unlink(missing_ok=True)
        git("add", "--all")
        if not git("status", "--porcelain", capture=True).strip():
            runner.output("The checkout already holds these files.\n")
            return False
        git(
            "-c", "user.name=Sunset Launcher", "-c", "user.email=sunset-launcher@localhost", "-c", "commit.gpgsign=false",
            "commit", "--quiet", "--no-verify", "-m", f"Import {project.bundle} from {origin}",
        )
        return True

    def build(self, project: Project, update: bool, runner: Runner) -> str:
        recipe = self._require_recipe(project)
        source = self.source(project)
        if project.release is not None and (update or not (source / ".git").exists()):
            self.download_release(project, runner)
        if project.bundle:
            # Nothing to fetch: a newer zip is imported first, then built like a first build.
            update = False
            if not (source / ".git").exists():
                raise SetupRequired(
                    f"Choose Install and select the folder the {project.bundle_name} zip was extracted to."
                )
        if project.upstream_unavailable and (update or not (source / ".git").exists()):
            raise OperationError(project.upstream_unavailable)
        env = self._build_environment()
        self._provide_dxc(recipe, env, runner)
        self._check_tools(project, recipe, env)
        values = self._values(project, recipe)
        steps = [(step, expand_command(step.command, values)) for step in recipe.steps]

        source.parent.mkdir(parents=True, exist_ok=True)
        def git(*args: str, capture: bool = False) -> str:
            return runner.run(("git", *args), source, env=env, capture=capture)

        cloned = not source.exists()
        if cloned:
            self._clone(project, env, runner)
        elif not (source / ".git").exists():
            raise OperationError(f"The source folder is not a Git checkout: {source}")

        # A checkout of an earlier upstream address moves to the new one on any build: a layer that was renamed there
        # (new artifact, new history) would otherwise build its old sources under the new recipe.
        # So does a checkout imported from a zip, which has no origin, once its layer has a repository.
        origin = "" if cloned or project.bundle else self._origin(lambda *args: git(*args, capture=True))
        moved = not cloned and not project.bundle and bool(project.repository) and (
            not origin or (bool(project.previous_repositories) and self._moved(project, origin)))
        update = update or moved
        if update and not cloned:
            self._check_origin(project, origin, git, runner)
            changed = git("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=untracked", capture=True)
            if changed:
                raise OperationError("The checkout has local tracked changes. Commit or stash them before updating.")
            runner.output("Fetching upstream updates…\n")
            git("fetch")

        record = self._record_path(project)
        if update and not cloned:
            record.unlink(missing_ok=True)
            if moved:
                self._follow_new_upstream(git, runner)
            elif self._history_restarted(git):
                runner.output("Upstream published a new history, and this checkout has no commits of its own.\n")
                branch = git("symbolic-ref", "--short", "HEAD", capture=True).strip()
                git("checkout", "-B", branch, git("rev-parse", "--abbrev-ref", "@{upstream}", capture=True).strip())
            else:
                runner.output("Fast-forwarding the checkout…\n")
                git("merge", "--ff-only", "@{upstream}")
        # A custom layer's recipe may add its target itself, as its first step.
        if recipe.rust_target and not any(step.command[:3] == ("rustup", "target", "add") for step in recipe.steps):
            rustc = env.get("RUSTC", "rustc")
            target_output = runner.run(
                (rustc, "--print", "target-libdir", "--target", recipe.rust_target),
                source, env=env, capture=True,
            ).splitlines()
            if not target_output or not any(Path(target_output[-1]).glob("libcore-*.rlib")):
                raise SetupRequired(
                    f"Rust target {recipe.rust_target} is missing. "
                    f"Add it to the active toolchain with rustup target add {recipe.rust_target}."
                )
        if (source / ".gitmodules").is_file():
            git("submodule", "update", "--init", "--recursive")
        rust_flags = recipe.rust_flags
        if recipe.cpu_rust_flags and (variant := cpu_variant()) and (flags := dict(recipe.cpu_rust_flags).get(variant)):
            # Built for this processor, as the layer's team builds its own release for it.
            runner.output(f"This processor takes the {variant} build: compiling with {flags}.\n")
            rust_flags = " ".join(filter(None, (rust_flags, flags)))
        if rust_flags:
            env["RUSTFLAGS"] = " ".join(filter(None, (env.get("RUSTFLAGS"), rust_flags)))
        if sys.platform == "linux" and any("xwin" in step.command for step in recipe.steps):
            self._case_headers(project, env, runner)
            if recipe.cross_c_flags:
                # CL comes before the command's own arguments; _CL_ would land after cc's `--`, as a file.
                env["CL"] = " ".join(filter(None, (env.get("CL"), *recipe.cross_c_flags)))

        companion_before = {
            name: self._build_file(source / name) for name in recipe.companion_outputs
        }
        artifact = self._artifact(project, recipe)
        with self._preserve_offline_build(project, artifact, record):
            record.unlink(missing_ok=True)
            # A program the checkout holds itself (a custom layer or a zip that comes built, or a launcher script) stays.
            relative = artifact.relative_to(source).as_posix() if artifact.is_relative_to(source) else ""
            if not ((project.custom or project.bundle) and relative and git("ls-files", "--", relative, capture=True)):
                artifact.unlink(missing_ok=True)
            for step, command in steps:
                runner.output(f"\n{step.label}\n")
                runner.run(command, Path(step.working_directory.format_map(values)), env=env)

            # A custom layer's program may be a pattern, matched once it is built.
            artifact = self._artifact(project, recipe)
            if self._build_file(artifact) is None:
                raise OperationError(f"The build did not produce {recipe.artifact}. The upstream build layout may have changed.")
            revision = git("rev-parse", "HEAD", capture=True)
            outputs = {recipe.artifact: self._digest(artifact)}
            for name, before in companion_before.items():
                path = source / name
                after = self._build_file(path)
                if after is not None and (before is None or after.st_mtime_ns != before.st_mtime_ns or after.st_ino != before.st_ino):
                    outputs[name] = self._digest(path)
            runner.check_cancelled()
            temporary = record.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({"revision": revision, "artifact": recipe.artifact, "outputs": outputs}), encoding="utf-8",
            )
            temporary.replace(record)
        return revision

    def _clone(self, project: Project, env: dict[str, str], runner: Runner) -> None:
        source = self.source(project)
        source.parent.mkdir(parents=True, exist_ok=True)
        runner.output("Cloning upstream source…\n")
        with tempfile.TemporaryDirectory(prefix=".clone-", dir=source.parent) as folder:
            staged = Path(folder) / "source"
            # Rust build trees can exceed the legacy 260-character Windows path limit.
            long_paths = ("-c", "core.longpaths=true") if os.name == "nt" else ()
            branch = ("--branch", project.branch) if project.branch else ()
            runner.run(("git", "clone", *long_paths, *branch, "--", project.repository, str(staged)), source.parent, env=env)
            runner.check_cancelled()
            staged.rename(source)

    def prepare_source(self, project: Project, runner: Runner, bundle_folder: Path | None = None) -> str:
        """Put a catalog layer's source in place to be read before it builds: clone it, or import its zip. A checkout
        that is already there is read as it is (its build brings it up to date). Nothing of it runs. Returns the
        commit."""
        env = {**self._build_environment(), "GIT_TERMINAL_PROMPT": "0"}
        if not shutil.which("git", path=host_environment(env).get("PATH")):
            raise SetupRequired(f"Git is needed to install {project.name}. " + describe_missing(["git"]))
        source = self.source(project)
        if project.bundle:
            if bundle_folder is not None:
                self.import_bundle(project, bundle_folder, runner)
            elif project.release is not None and not (source / ".git").exists():
                self.download_release(project, runner)
            elif not (source / ".git").exists():
                raise SetupRequired(f"Choose Install and select the folder the {project.bundle_name} zip was extracted to.")
        elif not source.exists():
            if project.upstream_unavailable:
                raise OperationError(project.upstream_unavailable)
            self._clone(project, env, runner)
        elif not (source / ".git").exists():
            raise OperationError(f"The source folder is not a Git checkout: {source}")
        return runner.run(("git", "rev-parse", "HEAD"), source, env=env, capture=True).strip()

    def upstream_changes(self, project: Project, runner: Runner) -> Changes:
        """Fetch upstream and list what an update would bring since the build. The checkout itself stays as it is."""
        if project.bundle:
            raise OperationError(f"{project.name} comes as a zip, so it has no upstream history to show.")
        if project.upstream_unavailable:
            raise OperationError(project.upstream_unavailable)
        source = self.source(project)
        if not (source / ".git").exists():
            raise OperationError(f"Install {project.name} first.")
        env = {**self._build_environment(), "GIT_TERMINAL_PROMPT": "0"}
        if not shutil.which("git", path=host_environment(env).get("PATH")):
            raise SetupRequired("Git is needed to see upstream changes. " + describe_missing(["git"]))

        def git(*args: str, capture: bool = True) -> str:
            return runner.run(("git", *args), source, env=env, capture=capture)

        origin = self._origin(git)
        if not origin:
            raise OperationError(f"{project.name} was imported from a zip: its next update moves it to "
                                 f"{project.repository}, whose history is new to it.")
        self._check_origin(project, origin, git, runner)
        runner.output("Fetching upstream changes (the checkout is left as it is)…\n")
        git("fetch", capture=False)
        latest = ""
        for upstream in ("@{upstream}", "refs/remotes/origin/HEAD"):
            try:
                latest = git("rev-parse", "--verify", "--quiet", f"{upstream}^{{commit}}").strip()
                break
            except Cancelled:
                raise
            except OperationError:
                continue
        if not latest:
            raise OperationError("The checkout does not track a branch on origin.")
        current = self.revision(project) or git("rev-parse", "HEAD").strip()
        span = f"{current}..{latest}"
        try:
            total = int(git("rev-list", "--count", span).strip() or 0)
        except ValueError:
            total = 0
        commits = tuple(git("log", f"--max-count={COMMITS_SHOWN}", "--date=short",
                            "--format=%h  %ad  %an: %s", span).splitlines())
        files = tuple(git("diff", "--stat=160,120", "--stat-count=400", current, latest).splitlines())
        diff = git("diff", "--no-color", "--unified=0", "--no-ext-diff", current, latest) if commits else ""
        return Changes(current, latest, commits, files, diff[:DIFF_LIMIT], max(0, total - len(commits)),
                       len(diff) > DIFF_LIMIT)

    def fetch_source(self, project: Project, runner: Runner) -> str:
        """Clone a custom layer's repository, or bring its checkout up to date, so it can be read before it builds.
        Nothing of the repository's runs. Returns the commit."""
        env = {**self._build_environment(), "GIT_TERMINAL_PROMPT": "0"}
        if not shutil.which("git", path=host_environment(env).get("PATH")):
            raise SetupRequired("Git is needed to add a layer from its repository. " + describe_missing(["git"]))
        source = self.source(project)

        def git(*args: str, capture: bool = False) -> str:
            return runner.run(("git", *args), source, env=env, capture=capture)

        if not source.exists():
            self._clone(project, env, runner)
        elif not (source / ".git").exists():
            raise OperationError(f"The source folder is not a Git checkout: {source}")
        else:
            origin = git("config", "--get", "remote.origin.url", capture=True)
            if not self._matches_origin(origin, project.repository):
                raise OperationError(
                    f"The checkout in {source} comes from {origin}, not {project.repository}. Remove the layer and add it again."
                )
            changed = git("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=untracked", capture=True)
            if not changed:
                runner.output("Fetching upstream updates…\n")
                git("fetch")
                git("merge", "--ff-only", "@{upstream}")
            else:
                runner.output("The checkout has local changes, so it is read as it is.\n")
        return git("rev-parse", "HEAD", capture=True)

    @contextmanager
    def _preserve_offline_build(self, project: Project, artifact: Path, record: Path):
        if not project.upstream_unavailable:
            yield
            return
        artifact_info = self._build_file(artifact)
        record_info = self._build_file(record)
        if artifact_info is None or record_info is None or self.revision(project) is None:
            yield
            return

        # Cargo can hard-link its executable to another output. Keep an independent copy.
        folder = Path(tempfile.mkdtemp(prefix=".build-backup-", dir=record.parent))
        saved_artifact = folder / "artifact"
        saved_record = folder / "build.json"
        keep_backup = False
        try:
            shutil.copy2(artifact, saved_artifact)
            shutil.copy2(record, saved_record)
            try:
                yield
            except BaseException:
                keep_backup = True
                try:
                    if artifact.parent.resolve() != artifact.parent.absolute():
                        raise OSError(f"The output folder was redirected: {artifact.parent}")
                    artifact.parent.mkdir(parents=True, exist_ok=True)
                    saved_artifact.replace(artifact)
                    # Keep legacy timestamp-based deletion working for an unchanged executable.
                    if max(artifact_info.st_mtime_ns, artifact_info.st_ctime_ns) <= record_info.st_mtime_ns:
                        os.utime(saved_record, ns=(
                            record_info.st_atime_ns, max(record_info.st_mtime_ns, artifact.stat().st_ctime_ns),
                        ))
                    saved_record.replace(record)
                except (OSError, RuntimeError) as error:
                    raise OperationError(f"Could not restore the previous build. Backup files are in {folder}: {error}") from error
                keep_backup = False
                raise
        finally:
            if not keep_backup:
                shutil.rmtree(folder, ignore_errors=True)

    def shader_usage(self, project: Project, runner: Runner) -> int:
        recipe = self._require_recipe(project)
        return cache_usage(self.project_dir(project), recipe, runner.check_cancelled)

    def clear_shader_cache(self, project: Project, runner: Runner) -> int:
        recipe = self._require_recipe(project)
        total = 0
        removed = 0
        for path, info in cache_files(self.project_dir(project), recipe, runner.check_cancelled):
            runner.check_cancelled()
            if remove_cache_file(path, info):
                total += info.st_size
                removed += 1
        remove_empty_blob_folders(self.project_dir(project), recipe)
        runner.output(f"Removed {removed:,} shader cache files ({total:,} bytes).\n")
        return self.shader_usage(project, runner)

    def game_path(self, project: Project, raw: str) -> Path:
        if not raw.strip():
            raise OperationError("Choose the game files before launching.")
        game = Path(raw).expanduser().resolve()
        if game.is_file():
            return game
        if game.is_dir():
            if project.game_input == "either":
                return game
            raise OperationError(f"Choose the game executable inside the shared game folder to launch {project.name}.")
        expected = "file or folder" if project.game_input == "either" else "file"
        raise OperationError(f"The selected {expected} could not be found: {game}")

    def _invocation(
        self, project: Project, recipe: Recipe, template: Sequence[str], game: Path,
        proton: ProtonInstall | None, runner: Runner, *, prepared_prefix: Path | None, options: str,
        console_mode: str | None, extra_args: Sequence[str] | None = None, extra_env: dict[str, str] | None = None,
        proton_verb: str = "run", settings_as_args: bool = False,
    ) -> tuple[list[str], dict[str, str] | None, Path]:
        """Build a launch-style command with the runtime, cache and setting environment a launch uses."""
        option_env, option_args = parse_launch_options(options)
        user_settings = dict(option_env)
        launch_env = launch_settings(recipe, gpu_vendor())
        if (settings_as_args and recipe.settings_arg) or recipe.settings_words:
            # The user's entries come after the layer's, so they win.
            prefix = recipe.setting_prefix
            moved = [(key, value) for key, value in (*launch_env, *option_env.items()) if key.startswith(prefix)]
            flag = () if recipe.settings_words else (recipe.settings_arg,)
            setting_args = [part for key, value in moved for part in (*flag, f"{key}={value}")]
            if extra_args is None:
                option_args = [*setting_args, *option_args]
            else:
                extra_args = [*setting_args, *extra_args]
            launch_env = tuple((key, value) for key, value in launch_env if not key.startswith(prefix))
            option_env = {key: value for key, value in option_env.items() if not key.startswith(prefix)}
        values = self._values(project, recipe)
        values["game"] = proton_game_path(game) if recipe.runtime == "proton" else str(game)
        folder = game if game.is_dir() else game.parent
        values["game_dir"] = proton_game_path(folder) if recipe.runtime == "proton" else str(folder)
        if recipe.console_modes:
            mode = recipe.console_modes[0] if console_mode is None else console_mode
            if mode not in recipe.console_modes:
                raise OperationError(f"Unsupported console mode for {project.name}: {mode}")
            if not recipe.console_env:
                for arg in option_args:
                    if arg == "--":
                        break
                    if arg == "--console" or arg.startswith("--console="):
                        raise OperationError("Choose the console mode in the selector and remove --console from Launch options.")
            values["console_mode"] = mode
            if extra_args is None and (console_args := dict(recipe.console_args).get(mode)):
                option_args = [*console_args, *option_args]
            if recipe.console_env and (device := dict(recipe.console_env_values).get(mode)):
                extra_env = {recipe.console_env: device, **(extra_env or {})}
        command = expand_command(template, values, option_args if extra_args is None else extra_args)
        env = None
        if recipe.runtime == "proton":
            if proton is None:
                raise OperationError("Select an installed Proton version before launching.")
            if prepared_prefix is not None and recipe.prepared_wine_env:
                command, env = prepared_wine_launch(
                    proton, Path(command[0]), command[1:], prepared_prefix, recipe.prepared_wine_env,
                )
            else:
                command, env = proton_launch(
                    proton, Path(command[0]), command[1:], self.prefix(project), game_path=game,
                    tool_path=host_environment().get("PATH"), verb=proton_verb,
                )
        extra_env = self._layer_files(project, recipe, runner, dict(extra_env or {}))
        if recipe.launch_paths or recipe.launch_files:
            env = os.environ.copy() if env is None else env
            for variable, directory in recipe.launch_paths:
                path = self._layer_path(project, directory)
                if not directory.startswith("{repo}"):
                    path.parent.mkdir(parents=True, exist_ok=True)
                env[variable] = proton_game_path(path) if recipe.runtime == "proton" else str(path)
            for variable, file, shipped in recipe.launch_files:
                path = self._layer_path(project, file)
                if not path.is_file():
                    start = self._layer_path(project, shipped)
                    if not start.is_file():
                        continue
                    path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(start, path)
                env[variable] = proton_game_path(path) if recipe.runtime == "proton" else str(path)
        if recipe.shader_cache:
            env = os.environ.copy() if env is None else env
            configure_shader_cache(recipe, self.project_dir(project), env)
        if recipe.runtime == "proton" and env is not None:
            configure_gpu_cache(self.project_dir(project), env)
        if launch_env or recipe.run_env:
            env = os.environ.copy() if env is None else env
            for key, value in recipe.run_env:
                env.setdefault(key, value)
            # A picked setting comes after the layer's own and wins over it, as with settings_arg; the user's
            # environment still wins over both.
            for key, value in dict(launch_env).items():
                env.setdefault(key, value)
        if extra_env:
            env = os.environ.copy() if env is None else env
            env.update(extra_env)
        if option_env:
            # The user's settings win over recipe defaults. DLL overrides add up instead: Wine reads the last
            # entry for a DLL, so the user's still win.
            env = os.environ.copy() if env is None else env
            env.update(option_env)
            if "WINEDLLOVERRIDES" in option_env and "WINEDLLOVERRIDES" in extra_env:
                env["WINEDLLOVERRIDES"] = f"{extra_env['WINEDLLOVERRIDES']};{option_env['WINEDLLOVERRIDES']}"
        if user_settings:
            runner.output("Launch settings: " + " ".join(f"{key}={value}" for key, value in user_settings.items()) + "\n")
        return command, env, Path(recipe.working_directory.format_map(values))

    def downloads_root(self) -> Path:
        return self.data / "downloads"

    def _layer_files(self, project: Project, recipe: Recipe, runner: Runner, extra_env: dict[str, str]) -> dict[str, str]:
        """The environment for files a layer loads at run time: Microsoft's compiler under Proton, fetched here if
        it is missing, and NVIDIA's Streamline files when they were fetched."""
        root = self.downloads_root()
        if recipe.native_d3dcompiler and recipe.runtime == "proton":
            beside = self._artifact(project, recipe).parent
            if not (beside / "d3dcompiler_47.dll").exists() and downloads.ready(downloads.D3DCOMPILER, root) is None:
                self._fetch(downloads.D3DCOMPILER, runner, timeout=20)
            if downloads.place(downloads.D3DCOMPILER, root, "d3dcompiler_47.dll", beside):
                previous = extra_env.get("WINEDLLOVERRIDES")
                extra_env["WINEDLLOVERRIDES"] = f"{previous};d3dcompiler_47=n,b" if previous else "d3dcompiler_47=n,b"
            else:
                runner.output("Microsoft's D3DCompiler is missing, so Wine's own is used. Series S may not draw.\n")
        if recipe.streamline and (sdk := downloads.ready(downloads.STREAMLINE, root)) is not None:
            # NVIDIA's files were agreed to and fetched; a build from before Ray Reconstruction lacks its two.
            if recipe.ray_reconstruction and downloads.ready(downloads.STREAMLINE_RR, root) is None:
                self._fetch(downloads.STREAMLINE_RR, runner, timeout=120)
            extra_env[recipe.streamline_env or f"{recipe.setting_prefix}STREAMLINE_DIR"] = proton_game_path(sdk) if recipe.runtime == "proton" else str(sdk)
        if recipe.fidelityfx and (amd := downloads.ready(downloads.FIDELITYFX, root)) is not None:
            extra_env[recipe.fidelityfx_env or f"{recipe.setting_prefix}FIDELITYFX_DIR"] = proton_game_path(amd) if recipe.runtime == "proton" else str(amd)
        if recipe.xess_env and (intel := downloads.ready(downloads.XESS, root)) is not None:
            extra_env[recipe.xess_env] = proton_game_path(intel) if recipe.runtime == "proton" else str(intel)
        return extra_env

    def _fetch(self, archive: downloads.Archive, runner: Runner, *, timeout: float = 60) -> bool:
        """Fetch an archive's files, reporting a failure instead of raising it."""
        try:
            downloads.fetch(archive, self.downloads_root(), runner.output, timeout=timeout, check=runner.check_cancelled)
        except Cancelled:
            raise
        except (OSError, zipfile.BadZipFile, ValueError) as error:
            runner.output(f"Could not download {archive.label}: {error}\n")
            return False
        return True

    def needs_dlss_files(self, project: Project) -> bool:
        recipe = recipe_for(project)
        if recipe is None or not recipe.streamline:
            return False
        root = self.downloads_root()
        return downloads.ready(downloads.STREAMLINE, root) is None or (
            recipe.ray_reconstruction and downloads.ready(downloads.STREAMLINE_RR, root) is None)

    def needs_amd_files(self, project: Project) -> bool:
        recipe = recipe_for(project)
        return recipe is not None and recipe.fidelityfx and downloads.ready(downloads.FIDELITYFX, self.downloads_root()) is None

    def needs_xess_files(self, project: Project) -> bool:
        recipe = recipe_for(project)
        return recipe is not None and bool(recipe.xess_env) and downloads.ready(downloads.XESS, self.downloads_root()) is None

    def fetch_layer_files(self, project: Project, runner: Runner, *, dlss: bool = False, amd: bool = False,
                          xess: bool = False) -> None:
        """After a build: fetch what the layer loads at run time. A failure leaves the build as it is."""
        recipe = recipe_for(project)
        if recipe is None:
            return
        if recipe.native_d3dcompiler and recipe.runtime == "proton" and self._fetch(downloads.D3DCOMPILER, runner):
            downloads.place(downloads.D3DCOMPILER, self.downloads_root(), "d3dcompiler_47.dll",
                            self._artifact(project, recipe).parent)
        if recipe.streamline and dlss and self._fetch(downloads.STREAMLINE, runner, timeout=120) \
                and recipe.ray_reconstruction:
            self._fetch(downloads.STREAMLINE_RR, runner, timeout=120)
        if recipe.fidelityfx and amd:
            self._fetch(downloads.FIDELITYFX, runner, timeout=120)
        if recipe.xess_env and xess:
            self._fetch(downloads.XESS, runner, timeout=120)

    def _cpu_build(self, project: Project, recipe: Recipe, runner: Runner) -> Recipe:
        """The recipe with the layer's program for this processor in place of its usual one, when it ships one."""
        if not recipe.cpu_artifacts or not (variant := cpu_variant()):
            return recipe
        artifact = dict(recipe.cpu_artifacts).get(variant)
        if not artifact or not artifact_path(self.source(project), artifact).is_file():
            return recipe
        runner.output(f"This processor takes the {variant} build: starting {Path(artifact).name}.\n")
        return replace(recipe, artifact=artifact)

    def launch(
        self, project: Project, raw_game: str, proton: ProtonInstall | None,
        runner: Runner, *, prepared_prefix: Path | None = None, options: str = "", console_mode: str | None = None,
        display_mode: str | None = None, frame_rate: str | None = None, hdr: bool = False,
        picks: dict[str, str] | None = None,
    ) -> None:
        recipe = self._require_recipe(project)
        if self.revision(project) is None:
            raise OperationError("Build this project successfully before launching.")
        game = self.game_path(project, raw_game)
        recipe = self._cpu_build(project, recipe, runner)
        # The picked window mode and frame rate cap; Launch options' own entry for either variable still wins.
        display = {}
        if display_mode and recipe.display_env:
            if display_mode not in {value for _, value in recipe.display_modes}:
                raise OperationError(f"Unsupported display mode for {project.name}: {display_mode}")
            if display_mode == CENTERED and not centered.supported():
                raise OperationError("Centered 16:9 needs KDE Plasma. Choose another Window mode.")
            display = {recipe.display_env: "windowed" if display_mode == CENTERED else display_mode}
            if display_mode == CENTERED:
                display.update(CENTERED_ENV)
        if frame_rate is not None and recipe.frame_rate_env:
            if frame_rate not in {value for _, value in recipe.frame_rates}:
                raise OperationError(f"Unsupported frame rate cap for {project.name}: {frame_rate}")
            if frame_rate:
                display[recipe.frame_rate_env] = frame_rate
            # The layer's own choice: the cap it would start with is left out, so its menu decides.
            recipe = replace(recipe, launch_env=tuple(
                (key, value) for key, value in recipe.launch_env if key != recipe.frame_rate_env))
        for picker in recipe.pickers:
            value = (picks or {}).get(picker.key, "")
            if value not in {choice for _, choice in picker.choices}:
                raise OperationError(f"Unsupported {picker.title} for {project.name}: {value}")
            if value:
                display[picker.env] = value
        if hdr and recipe.hdr_env:
            if not os.environ.get("WAYLAND_DISPLAY"):
                raise OperationError("HDR needs a Wayland desktop session, and this one is X11. Turn HDR off to launch.")
            if recipe.runtime == "proton":
                if prepared_prefix is not None and recipe.prepared_wine_env:
                    raise OperationError("HDR does not work with a prepared Wine prefix. Turn one of them off to launch.")
                if proton is not None and not supports_wayland(proton):
                    raise OperationError(f"{proton.name} cannot draw through Wayland, which HDR needs. Choose GE-Proton "
                                         "or Proton-CachyOS, or turn HDR off.")
                display.update(HDR_ENV)
            # Among the layer's own settings, so they go where it reads those and Launch options still win.
            recipe = replace(recipe, launch_env=(*recipe.launch_env, *recipe.hdr_env))
            runner.output("HDR is on, through Wayland. The display's own HDR has to be on in the desktop's settings.\n")
        command, env, cwd = self._invocation(
            project, recipe, recipe.command, game, proton, runner,
            prepared_prefix=prepared_prefix, options=options, console_mode=console_mode, settings_as_args=True,
            extra_env=display,
        )
        try:
            self.sync_saves(project, all_projects(), runner)
        except (OSError, saves.SaveError) as error:
            runner.output(f"Shared saves were not brought in: {error}\n")
        if display_mode == CENTERED and display:
            with centered.centered_window(Path(recipe.artifact).name, host_environment(), runner.output):
                runner.run(command, cwd, env=env)
        else:
            runner.run(command, cwd, env=env)

    def warm_up(
        self, project: Project, raw_game: str, proton: ProtonInstall | None, runner: Runner, *,
        prepared_prefix: Path | None = None, options: str = "", console_mode: str | None = None,
        jobs: int | None = None, pipelines: bool = False,
    ) -> str:
        """Run the layer's own shader warm-up for the game and return the warmed revision.

        Launch options' VAR=value settings apply, since they can change what a run compiles.
        Their arguments do not: they belong to the game or the run command.
        """
        recipe = self._require_recipe(project)
        if not recipe.warmup:
            raise OperationError(f"{project.name} has no shader warm-up.")
        revision = self.revision(project)
        if revision is None:
            raise OperationError("Build this project successfully before warming up shaders.")
        game = self.game_path(project, raw_game)
        extra_args: list[str] = []
        extra_env: dict[str, str] = {}
        if jobs:
            if recipe.warmup_jobs_arg:
                extra_args = [recipe.warmup_jobs_arg, str(jobs)]
            extra_env = {name: str(jobs) for name in recipe.warmup_jobs_env}
        if recipe.runtime == "proton":
            # Proton's run verb loses the program's console output, and with it the progress.
            # runinprefix keeps it but skips the prefix setup that selects DXVK and vkd3d-proton.
            extra_env = {"WINEDLLOVERRIDES": PROTON_GRAPHICS_OVERRIDES, **extra_env}
        templates = [recipe.warmup]
        if pipelines and recipe.warmup_pipelines:
            templates.append(recipe.warmup_pipelines)
        for template in templates:
            if template is recipe.warmup_pipelines:
                runner.output("\nMaking the GPU pipelines earlier runs recorded…\n")
            command, env, cwd = self._invocation(
                project, recipe, template, game, proton, runner, prepared_prefix=prepared_prefix,
                options=options, console_mode=console_mode, extra_args=extra_args, extra_env=dict(extra_env),
                proton_verb="runinprefix",
            )
            runner.run(command, cwd, env=env)
        return revision
