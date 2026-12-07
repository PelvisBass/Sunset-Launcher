"""Locate generated shader and pipeline caches without traversing linked folders."""

from __future__ import annotations

import os
import re
import stat
from errno import ELOOP, ENOENT, ENOTDIR
from collections.abc import Callable, Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from .catalog import Recipe
from .proton import proton_game_path


WINE_LOCAL_APP_DATA = Path("drive_c/users/steamuser/AppData/Local")
# larp keeps its compiled pipelines apart, one folder per GPU and driver (blobs-windows-v1-<adapter>-<driver>-plain) or
# per vkd3d-proton build under Wine (blobs-<host>), each entry in a folder named by its first two hex digits. Its lists
# of the pipelines earlier runs made (created-*.bin, *-pipelines.txt) stay: they are what it compiles at the menu.
LARP_BLOBS = r"blobs(?:-[A-Za-z0-9-]+)?"
LARP_BLOB_ENTRY = re.compile(rf"pipelines/{LARP_BLOBS}/[a-f0-9]{{2}}/[a-f0-9]{{30}}")
LARP_MANIFEST = re.compile(rf"pipelines/{LARP_BLOBS}/warm-manifest-v1\.bin")
VICTORY_FILES = re.compile(
    r"(?:shaders/(?:[a-f0-9]{16}/)?[a-f0-9]{2}/[a-f0-9]{62}"
    r"|pipelines/(?:host-pipelines\.(?:bin|next|tmp)|(?:early|prebuilt)-pipelines\.txt)"
    rf"|pipelines/{LARP_BLOBS}/(?:[a-f0-9]{{2}}/[a-f0-9]{{30}}|warm-manifest-v1)(?:\.\d+\.tmp)?"
    rf"|{LARP_MANIFEST.pattern})"
)
LARP_BLOB_FOLDER = re.compile(LARP_BLOBS)
VKD3D_FILES = re.compile(r"vkd3d-proton(?:\.[^/]+)?\.cache(?:\.write)?")
STEAM_FILES = re.compile(r"(?:[^/]+/)*[^/]+\.(?:dxvk-cache|foz|foz\.idx)")
# The GPU driver's own pipeline cache for a Proton layer (NVIDIA's, or Mesa's for AMD and Intel).
GPU_FILES = re.compile(r"(?:nvidia|mesa)/.+")
GPU_CACHE = "runtime/gpu-cache"


def configure_gpu_cache(project_dir: Path, environment: dict[str, str]) -> None:
    """A driver pipeline cache of the layer's own, with no size cap, as Steam gives each game.

    Outside Steam the drivers share one size-capped cache, and a game's
    thousands of pipelines push its own older ones out, so they are made again in a later session."""
    cache = project_dir / GPU_CACHE
    for variable, value in (
        ("__GL_SHADER_DISK_CACHE", "1"),
        ("__GL_SHADER_DISK_CACHE_PATH", str(cache / "nvidia")),
        ("__GL_SHADER_DISK_CACHE_SKIP_CLEANUP", "1"),
        ("MESA_SHADER_CACHE_DIR", str(cache / "mesa")),
        ("MESA_SHADER_CACHE_MAX_SIZE", "10G"),
    ):
        environment.setdefault(variable, value)
    for folder in ("nvidia", "mesa"):
        if environment["__GL_SHADER_DISK_CACHE_PATH" if folder == "nvidia" else "MESA_SHADER_CACHE_DIR"] == str(cache / folder):
            (cache / folder).mkdir(parents=True, exist_ok=True)


def configure_shader_cache(recipe: Recipe, project_dir: Path, environment: dict[str, str]) -> None:
    """Use launcher-local storage unless the user selects their own cache."""
    cache = project_dir / "runtime/cache"
    if not recipe.shader_cache:
        return
    # Victory and its forks (Darner, larp, ...): the same cache under their own names.
    name = recipe.shader_cache
    if environment.get(f"{name.upper()}_CONFIG") or (project_dir / f"source/{name}.toml").is_file():
        return
    variable = f"{name.upper()}_CACHE_DIR"
    if variable not in environment:
        environment[variable] = proton_game_path(cache) if recipe.runtime == "proton" else str(cache)


def _unlinked(info: os.stat_result) -> bool:
    return not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _directory(path: Path) -> bool:
    path = path.absolute()
    if ".." in path.parts:
        return False
    try:
        for parent in (*reversed(path.parents), path):
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or not _unlinked(info):
                return False
    except FileNotFoundError:
        return False
    return True


def _locations(project_dir: Path, recipe: Recipe) -> Iterator[tuple[Path, re.Pattern[str]]]:
    runtime_cache = project_dir / "runtime/cache"
    prefix = project_dir / "compatdata"
    wine_data = (prefix / WINE_LOCAL_APP_DATA, prefix / "pfx" / WINE_LOCAL_APP_DATA)

    if recipe.shader_cache:
        yield runtime_cache, VICTORY_FILES
        if recipe.runtime == "proton":
            for root in wine_data:
                yield root / f"{recipe.shader_cache}/cache", VICTORY_FILES

    if recipe.runtime == "proton":
        yield project_dir / GPU_CACHE, GPU_FILES
        yield project_dir / "source", re.compile(r"vkd3d-proton\.cache(?:\.write)?")
        yield prefix / "shadercache", STEAM_FILES


def _valid_signature(path: Path, relative: str, pattern: re.Pattern[str], info: os.stat_result) -> bool:
    if path.name.startswith("vkd3d-proton"):
        signatures = (b"VKS",)
    elif pattern is VICTORY_FILES and relative.startswith("shaders/"):
        signatures = (b"VSH1", b"VSHE")
    elif pattern is VICTORY_FILES and LARP_BLOB_ENTRY.fullmatch(relative):
        signatures = (b"VICBLOB1",)
    elif pattern is VICTORY_FILES and LARP_MANIFEST.fullmatch(relative):
        signatures = (b"VICMAN01",)
    else:
        return True
    try:
        with path.open("rb") as stream:
            if not os.path.samestat(os.fstat(stream.fileno()), info):
                return False
            return stream.read(max(map(len, signatures))).startswith(signatures)
    except FileNotFoundError:
        return False


def _scan_folder(
    directory: str, prefix: str, pattern: re.Pattern[str], descend: bool,
) -> tuple[list[tuple[str, str, os.stat_result]], list[tuple[str, str]]]:
    """One folder's cache files by name (path, path under the root, stat), and its real subfolders to read next
    (with their prefix under the root). Plain strings: a cache holds tens of thousands of files."""
    files: list[tuple[str, str, os.stat_result]] = []
    folders: list[tuple[str, str]] = []
    try:
        children = os.scandir(directory)
    except (FileNotFoundError, NotADirectoryError):
        return files, folders
    with children:
        for child in children:
            try:
                info = child.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            mode = info.st_mode
            if stat.S_ISDIR(mode):
                if descend and _unlinked(info):
                    folders.append((child.path, f"{prefix}{child.name}/"))
            elif stat.S_ISREG(mode) and _unlinked(info):
                relative = prefix + child.name
                if pattern.fullmatch(relative):
                    files.append((child.path, relative, info))
    return files, folders


def _roots(project_dir: Path, recipe: Recipe) -> Iterator[tuple[Path, re.Pattern[str], bool]]:
    for root, pattern in _locations(project_dir, recipe):
        if _directory(root):
            # The checkout only has cache files at its root. Its build tree may be large.
            yield root, pattern, root != project_dir / "source"


def cache_files(
    project_dir: Path, recipe: Recipe, check_cancelled: Callable[[], None],
) -> Iterator[tuple[Path, os.stat_result]]:
    """The layer's cache files, each checked to be what its name says (by its header) before a clear removes it."""
    seen: set[Path] = set()
    for root, pattern, descend in _roots(project_dir, recipe):
        pending = [(str(root), "")]
        while pending:
            check_cancelled()
            files, folders = _scan_folder(*pending.pop(), pattern, descend)
            pending.extend(folders)
            for name, relative, info in files:
                path = Path(name)
                if path in seen:
                    continue
                # On Windows DirEntry can return zero for file identity fields.
                if os.name == "nt":
                    try:
                        info = path.lstat()
                    except FileNotFoundError:
                        continue
                    if not stat.S_ISREG(info.st_mode) or not _unlinked(info):
                        continue
                if _valid_signature(path, relative, pattern, info):
                    seen.add(path)
                    yield path, info


# On Linux each file's stat is a call that can wait on the disk when its metadata is not cached (as after a restart),
# so a few folders are read at once; Windows lists sizes with the names, leaving only Python's own work, which threads
# do not share. With the metadata cached, one thread measures ~30 GB in 115,000+ files in under a second.
SCAN_THREADS = 1 if os.name == "nt" else 4


def cache_usage(project_dir: Path, recipe: Recipe, check_cancelled: Callable[[], None]) -> int:
    """The bytes of the layer's cache files, by their names alone: a measure opens none of the tens of thousands
    there may be, while a clear (cache_files) reads each one's header before removing it."""
    seen: set[str] = set()
    total = 0
    pool = ThreadPoolExecutor(SCAN_THREADS, thread_name_prefix="cache-scan")
    try:
        pending = {pool.submit(_scan_folder, str(root), "", pattern, descend): (pattern, descend)
                   for root, pattern, descend in _roots(project_dir, recipe)}
        while pending:
            done, _ = wait(pending, timeout=0.25, return_when=FIRST_COMPLETED)
            check_cancelled()
            for future in done:
                pattern, descend = pending.pop(future)
                files, folders = future.result()
                for folder, prefix in folders:
                    pending[pool.submit(_scan_folder, folder, prefix, pattern, descend)] = (pattern, descend)
                for path, _, info in files:
                    if path not in seen:
                        seen.add(path)
                        total += info.st_size
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return total


def remove_empty_blob_folders(project_dir: Path, recipe: Recipe) -> None:
    """Remove larp's pipeline folders a clear left empty: each blobs-* folder and its 256 two-digit ones.

    rmdir removes only an empty folder and never follows a link, and each parent is checked to be a real folder."""
    for root, pattern in _locations(project_dir, recipe):
        pipelines = root / "pipelines"
        if pattern is not VICTORY_FILES or not _directory(pipelines):
            continue
        with os.scandir(pipelines) as folders:
            blobs = [Path(entry.path) for entry in folders if LARP_BLOB_FOLDER.fullmatch(entry.name)]
        for folder in blobs:
            if not _directory(folder):
                continue
            with os.scandir(folder) as children:
                buckets = [Path(entry.path) for entry in children if re.fullmatch(r"[a-f0-9]{2}", entry.name)]
            for bucket in (*buckets, folder):
                try:
                    if _directory(bucket):
                        bucket.rmdir()
                except OSError:
                    pass


def remove_cache_file(path: Path, scanned: os.stat_result) -> bool:
    """Recheck link and file identity before unlinking a candidate."""
    descriptor = None
    try:
        if os.unlink in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY"):
            absolute = path.absolute()
            if ".." in absolute.parts:
                return False
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            descriptor = os.open(absolute.anchor, flags)
            for part in absolute.parent.parts[1:]:
                child = os.open(part, flags, dir_fd=descriptor)
                os.close(descriptor)
                descriptor = child
            current = os.stat(absolute.name, dir_fd=descriptor, follow_symlinks=False)
        else:
            if not _directory(path.parent):
                return False
            current = path.lstat()
        if not stat.S_ISREG(current.st_mode) or not _unlinked(current):
            return False
        if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns) != (
            scanned.st_dev, scanned.st_ino, scanned.st_size, scanned.st_mtime_ns, scanned.st_ctime_ns,
        ):
            return False
        if descriptor is None:
            path.unlink()
        else:
            os.unlink(path.name, dir_fd=descriptor)
    except OSError as error:
        if error.errno in {ELOOP, ENOENT, ENOTDIR}:
            return False
        raise
    finally:
        if descriptor is not None:
            os.close(descriptor)
    return True
