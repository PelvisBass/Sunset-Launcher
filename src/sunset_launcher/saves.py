"""Game saves of the layers that keep them in a data folder of their own: list, back up, copy and share them.

Every VIctory-based layer (the Darner family, RAZDA4A, Whiplash, xmem, CNF's larp) keeps a title's
data in `<data>/<title id>`, in one layout. A save is that folder's `saves` (the title's save containers, under
`saves/<user>/<scid>/<name>~<id>`) and `storage` (its persistent local storage), as Darner's own F1 save sharing
defines it. The game's own settings (picture, controls, sound) are a save container too, `SettingsProfileSettings~<id>`:
it is never copied, and the save it lands in keeps its own, so each layer keeps the settings made for it.

Zips are Darner's: `saves/...` and `storage/...` entries, so a save exported here imports with Darner's F1 IMPORT
SAVE and the other way round. A zip made by hand with a folder around the save, or starting inside `saves`, reads too.

Shared saves: a title shared between layers is copied in before one of them launches, from the one layer whose save
changed since the last launch. If more than one changed, nothing is copied and the conflict waits for a choice: the
newest file is no guide, since every layer writes a fresh profile at its first start.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import stat
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

PARTS = ("saves", "storage")
NEEDED = "saves"
SETTINGS = "SettingsProfileSettings"
# The one player of the layers' Xbox services (their XUID, as 16 hex digits).
USER = "0009000000000001"
TITLE = re.compile(r"[0-9A-Fa-f]{8}")
CONTAINER = re.compile(r"[^~]+~[0-9A-Fa-f]{16}")
# The most a zip may unpack to: a save is a few megabytes.
MOST = 1 << 30
# Automatic backups kept per layer and title; ones made with Back up are kept until removed.
KEEP_AUTOMATIC = 20
MANUAL = "manual"


class SaveError(Exception):
    """A save could not be read, written or copied. Nothing was changed unless the message says so."""


@dataclass(frozen=True)
class TitleSave:
    title: str
    folder: Path
    modified: float
    size: int


@dataclass(frozen=True)
class Backup:
    path: Path
    created: float
    reason: str

    @property
    def manual(self) -> bool:
        return self.reason == MANUAL


def scid(title: str) -> str:
    """The title's service configuration ID as the layers name its folder: `00000000-0000-0000-0000-0000<title>`."""
    return f"00000000-0000-0000-0000-0000{title.lower()}"


def _is_settings(name: str) -> bool:
    return name.startswith(SETTINGS)


def _files(folder: Path) -> list[tuple[PurePosixPath, Path]]:
    """The save's files in `folder` (a title's data folder), by their names in a zip, without the game's settings."""
    found = []
    for part in PARTS:
        root = folder / part
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(folder)
            if any(_is_settings(piece) for piece in relative.parts):
                continue
            if path.is_symlink():
                raise SaveError(f"{path} is a link; a save has none.")
            if path.is_file():
                found.append((PurePosixPath(*relative.parts), path))
    return found


def _holds_save(files: list[tuple[PurePosixPath, Path]]) -> bool:
    """Whether a title's files (`_files`) hold a save: a file in its saves folder, not only empty folders."""
    return any(name.parts[0] == NEEDED for name, _ in files)


def titles(data: Path) -> list[TitleSave]:
    """The titles with a save in a layer's data folder, most recently saved first."""
    if not data.is_dir():
        return []
    found = []
    for folder in data.iterdir():
        if not (folder.is_dir() and TITLE.fullmatch(folder.name) and (folder / NEEDED).is_dir()):
            continue
        listed = _files(folder)
        # A game started once makes the save folders before it saves anything: no save yet.
        if not _holds_save(listed):
            continue
        files = [path for _, path in listed]
        stats = [path.stat() for path in files]
        modified = max((item.st_mtime for item in stats), default=(folder / NEEDED).stat().st_mtime)
        found.append(TitleSave(folder.name.upper(), folder, modified, sum(item.st_size for item in stats)))
    return sorted(found, key=lambda item: item.modified, reverse=True)


def fingerprint(folder: Path) -> str:
    """What the save in a title's data folder holds, as a digest: equal for equal saves, the game's settings aside.
    Empty when there is no save."""
    if not (folder / NEEDED).is_dir():
        return ""
    files = _files(folder)
    if not _holds_save(files):
        return ""
    digest = hashlib.sha256()
    for name, path in files:
        digest.update(str(name).encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def export(folder: Path, to: Path) -> Path:
    """Write the save in a title's data folder into the zip `to`, whole or not at all."""
    files = _files(folder)
    if not _holds_save(files):
        raise SaveError(f"There is no save in {folder}.")
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, path in files:
                archive.write(path, str(name))
        part.replace(to)
    except OSError as error:
        part.unlink(missing_ok=True)
        raise SaveError(f"Could not write {to}: {error}") from error
    return to


def _place(name: str, title: str) -> PurePosixPath | None:
    """Where an entry of a zip goes in a title's data folder: `saves/...` or `storage/...`, with at most one folder
    around them, or a zip that starts inside `saves`. None: not part of a save. A name that could reach out of the
    folder is refused."""
    parts = [piece for piece in re.split(r"[\\/]", name) if piece not in ("", ".")]
    for piece in parts:
        if piece == ".." or any(ord(c) < 32 or c in '<>:"|?*' for c in piece) or piece.endswith((" ", ".")):
            raise SaveError(f"{name}: not a name a save has.")
    if any(_is_settings(piece) for piece in parts):
        return None  # The game's settings: the save it lands in keeps its own.
    for at, piece in enumerate(parts[:2]):
        for known in PARTS:
            if piece.casefold() == known:
                return PurePosixPath(known, *parts[at + 1:])
    head = parts[:3]
    if (at := next((i for i, piece in enumerate(head) if piece.casefold() == USER), None)) is not None:
        return PurePosixPath(NEEDED, *parts[at:])
    if (at := next((i for i, piece in enumerate(head) if piece.casefold() == scid(title)), None)) is not None:
        return PurePosixPath(NEEDED, USER, *parts[at:])
    if (at := next((i for i, piece in enumerate(head) if CONTAINER.fullmatch(piece)), None)) is not None:
        return PurePosixPath(NEEDED, USER, scid(title), *parts[at:])
    return None


def read_zip(path: Path, title: str) -> dict[PurePosixPath, bytes]:
    """The save in a zip, by where each file goes. Nothing in it reaches outside the title's folder."""
    files: dict[PurePosixPath, bytes] = {}
    total = 0
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise SaveError(f"{info.filename}: a link; a save has none.")
                if info.flag_bits & 0x1:
                    raise SaveError(f"{info.filename}: encrypted.")
                place = _place(info.filename, title)
                if place is None:
                    continue
                if len(place.parts) < 2:
                    raise SaveError(f"{info.filename}: expected a save folder.")
                total += info.file_size
                if total > MOST:
                    raise SaveError(f"{path.name} unpacks to more than a save does.")
                files[place] = archive.read(info)
    except (OSError, zipfile.BadZipFile) as error:
        raise SaveError(f"Could not read {path.name}: {error}") from error
    if not any(place.parts[0] == NEEDED for place in files):
        raise SaveError(f"There is no save in {path.name} (no saves folder).")
    return files


def read_folder(folder: Path) -> dict[PurePosixPath, bytes]:
    return {name: path.read_bytes() for name, path in _files(folder)}


def _stamp() -> str:
    return time.strftime("%Y-%m-%d %H-%M-%S")


def backups(folder: Path) -> list[Backup]:
    """The backups in a layer's and title's backup folder, newest first."""
    if not folder.is_dir():
        return []
    found = []
    for path in folder.glob("*.zip"):
        match = re.fullmatch(r"(\d{4}-\d\d-\d\d \d\d-\d\d-\d\d) (.+?)(?: [0-9a-f]{12})?", path.stem)
        reason = match.group(2) if match else path.stem
        found.append(Backup(path, path.stat().st_mtime, reason))
    return sorted(found, key=lambda item: (item.created, item.path.name), reverse=True)


def back_up(folder: Path, to: Path, reason: str) -> Path | None:
    """Zip the save in a title's data folder into the backup folder `to`, unless the newest backup there holds the same
    save. Automatic backups beyond the newest few are removed. None: there is no save."""
    digest = fingerprint(folder)
    if not digest:
        return None
    tag = digest[:12]
    existing = backups(to)
    if existing and existing[0].path.stem.endswith(tag) and (reason != MANUAL or existing[0].manual):
        return existing[0].path
    path = export(folder, to / f"{_stamp()} {reason} {tag}.zip")
    for old in [item for item in backups(to) if not item.manual][KEEP_AUTOMATIC:]:
        old.path.unlink(missing_ok=True)
    return path


def replace(folder: Path, files: dict[PurePosixPath, bytes], backup_to: Path, reason: str) -> Path | None:
    """Put the save `files` in a title's data folder in place of the one there, keeping that one's game settings.
    The old save is backed up first; until every part is in place, the old one stays. The backup, if one was made."""
    backup = back_up(folder, backup_to, reason)
    folder.mkdir(parents=True, exist_ok=True)
    parts = [part for part in PARTS if part == NEEDED or any(name.parts[0] == part for name in files)]
    work = Path(tempfile.mkdtemp(prefix=".save-", dir=folder))
    moved: list[tuple[Path, Path]] = []
    try:
        prepared, previous = work / "prepared", work / "previous"
        for name, data in files.items():
            target = prepared.joinpath(*name.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        for part in parts:
            (prepared / part).mkdir(parents=True, exist_ok=True)
        # The game's settings made in this layer stay with it.
        old_saves = folder / NEEDED
        if old_saves.is_dir():
            for settings in old_saves.rglob(f"{SETTINGS}*"):
                if settings.is_dir():
                    shutil.copytree(settings, prepared / settings.relative_to(folder), dirs_exist_ok=True)
        previous.mkdir()
        for part in parts:
            if (folder / part).exists():
                (folder / part).rename(previous / part)
                moved.append((folder / part, previous / part))
        for part in parts:
            (prepared / part).rename(folder / part)
            moved.append((prepared / part, folder / part))
    except OSError as error:
        for origin, now in reversed(moved):
            try:
                now.rename(origin)
            except OSError:
                raise SaveError(f"Could not put the save in place ({error}), nor put the old one back. "
                                f"It is in {work}.") from error
        shutil.rmtree(work, ignore_errors=True)
        raise SaveError(f"Could not put the save in place: {error}. The save there is unchanged.") from error
    shutil.rmtree(work, ignore_errors=True)
    return backup


# --- Sharing ----------------------------------------------------------------------------------------------------------


@dataclass
class Share:
    """A title shared between layers. `records`: each layer's save as it was when last brought in line; `current`: the
    save they share; `conflict`: the layers whose saves changed apart, until one is picked."""

    layers: list[str] = field(default_factory=list)
    current: str = ""
    records: dict[str, str] = field(default_factory=dict)
    conflict: list[str] = field(default_factory=list)


def load_shares(path: Path) -> dict[str, Share]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise SaveError(f"Could not read {path}: {error}") from error
    shares = {}
    for title, item in (data.get("titles") or {}).items():
        if TITLE.fullmatch(title) and isinstance(item, dict):
            shares[title.upper()] = Share(
                [str(key) for key in item.get("layers", [])], str(item.get("current", "")),
                {str(key): str(value) for key, value in (item.get("records") or {}).items()},
                [str(key) for key in item.get("conflict", [])],
            )
    return shares


def save_shares(path: Path, shares: dict[str, Share]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"titles": {title: share.__dict__ for title, share in sorted(shares.items()) if share.layers}}
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=2), encoding="utf-8")
    part.replace(path)
