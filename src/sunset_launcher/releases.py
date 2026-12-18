"""Layers taken from their GitHub releases: which release and file to take, its download and its unpacking.

A release's zip is fetched whole under a `.part` name and kept only when it matches the SHA-256 GitHub lists for
it. It is unpacked into a folder of its own, refusing anything a layer's zip has no need for (links, absolute paths,
names that leave the folder), and the layer's folder in it is imported as a zip chosen by hand is.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import stat
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .downloads import USER_AGENT, ssl_context

API = "https://api.github.com"
# What a layer's zip may hold at most, unpacked: larp's are about 150 MB in 300 files.
MOST_BYTES = 8 << 30
MOST_FILES = 20_000


@dataclass(frozen=True)
class ReleaseSource:
    """A layer's GitHub releases. `assets`: (graphics card vendor, pattern of the file's name), the vendor's own first,
    else the first; `prereleases`: whether a release marked pre-release counts."""

    repository: str
    assets: tuple[tuple[str, str], ...]
    prereleases: bool = False

    @property
    def page(self) -> str:
        return f"https://github.com/{self.repository}/releases"


@dataclass(frozen=True)
class Asset:
    tag: str
    title: str
    name: str
    url: str
    size: int
    # GitHub's own SHA-256 of the file, "" when it lists none.
    sha256: str
    prerelease: bool


class ReleaseError(Exception):
    """No release to take, or one that could not be fetched or unpacked. Nothing was kept."""


def pattern_for(source: ReleaseSource, vendor: str) -> str:
    return next((pattern for card, pattern in source.assets if card and card == vendor), source.assets[0][1])


def pick(releases: list, source: ReleaseSource, vendor: str) -> Asset:
    """The newest release with a file for this card, from GitHub's list of releases. Newest by when each was
    published: GitHub lists them by when their tag was made, so a release can come after one its team published
    later (larp-more-better's hotfixes are listed after the release they fix)."""
    pattern = re.compile(pattern_for(source, vendor))
    listed = [release for release in releases if isinstance(release, dict)]
    listed.sort(key=lambda release: str(release.get("published_at") or ""), reverse=True)
    for release in listed:
        if release.get("draft") or (release.get("prerelease") and not source.prereleases):
            continue
        for item in release.get("assets") or ():
            name = str(item.get("name", ""))
            if not pattern.search(name):
                continue
            url = str(item.get("browser_download_url", ""))
            if not url.startswith(f"https://github.com/{source.repository}/releases/download/"):
                continue
            digest = str(item.get("digest") or "")
            return Asset(
                tag=str(release.get("tag_name", "")), title=str(release.get("name") or release.get("tag_name", "")),
                name=name, url=url, size=int(item.get("size") or 0),
                sha256=digest.removeprefix("sha256:").lower() if digest.startswith("sha256:") else "",
                prerelease=bool(release.get("prerelease")),
            )
    kind = "release or pre-release" if source.prereleases else "release"
    raise ReleaseError(f"{source.repository} has no {kind} with a file named like {pattern.pattern}.")


def _get(source: ReleaseSource, path: str, timeout: float):
    request = urllib.request.Request(
        f"{API}/repos/{source.repository}/{path}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl_context()) as response:
            return json.loads(response.read())
    except (OSError, ValueError) as error:
        raise ReleaseError(f"Could not read {source.repository}'s releases from GitHub: {error}") from error


def latest(source: ReleaseSource, vendor: str, *, timeout: float = 30) -> Asset:
    """The newest release with a file for this card. Without pre-releases, GitHub's own latest release first: a team
    that puts out many pre-releases can push its last release off a page of the list."""
    if not source.prereleases:
        try:
            release = _get(source, "releases/latest", timeout)
            if isinstance(release, dict):
                return pick([release], source, vendor)
        except ReleaseError:
            pass  # None marked latest, or no file for this card there: the list decides.
    releases = _get(source, "releases?per_page=100", timeout)
    if not isinstance(releases, list):
        raise ReleaseError(f"GitHub's answer for {source.repository}'s releases was not a list of releases.")
    return pick(releases, source, vendor)


def download(asset: Asset, folder: Path, output: Callable[[str], None], check: Callable[[], None],
             *, timeout: float = 60) -> Path:
    """Fetch the release's file into `folder`, kept only when it matches GitHub's SHA-256."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / asset.name
    part = folder / f"{asset.name}.part"
    output(f"Downloading {asset.name} ({asset.size / 2**20:.0f} MB) from {asset.tag}…\n")
    digest, size, shown = hashlib.sha256(), 0, 0
    request = urllib.request.Request(asset.url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl_context()) as source, part.open("wb") as out:
            while block := source.read(1 << 20):
                check()
                digest.update(block)
                out.write(block)
                size += len(block)
                if asset.size and size * 10 // asset.size > shown:
                    shown = size * 10 // asset.size
                    output(f"  {shown * 10}%\n")
    except BaseException as error:
        part.unlink(missing_ok=True)
        if isinstance(error, OSError):
            raise ReleaseError(f"Could not download {asset.name}: {error}") from error
        raise
    if asset.sha256 and digest.hexdigest() != asset.sha256:
        part.unlink(missing_ok=True)
        raise ReleaseError(f"{asset.name} did not match the SHA-256 GitHub lists for it. Nothing was kept.")
    output("  Matches the SHA-256 GitHub lists for it.\n" if asset.sha256 else "  GitHub lists no SHA-256 for it.\n")
    part.replace(target)
    return target


def unpack(path: Path, into: Path) -> None:
    """Unpack a layer's zip into the empty folder `into`, refusing what a layer's zip never holds."""
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MOST_FILES or sum(info.file_size for info in infos) > MOST_BYTES:
                raise ReleaseError(f"{path.name} unpacks to more than a layer's zip does.")
            for info in infos:
                name = info.filename.replace("\\", "/")
                parts = PurePosixPath(name).parts
                if not parts or name.startswith("/") or ".." in parts or ":" in parts[0]:
                    raise ReleaseError(f"{path.name}: {info.filename} would land outside its folder.")
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ReleaseError(f"{path.name}: {info.filename} is a link.")
                if info.flag_bits & 0x1:
                    raise ReleaseError(f"{path.name}: {info.filename} is encrypted.")
                target = into.joinpath(*parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out, 1 << 20)
    except (OSError, zipfile.BadZipFile) as error:
        raise ReleaseError(f"Could not unpack {path.name}: {error}") from error


def layer_root(folder: Path, marker: str) -> Path | None:
    """The layer's folder in an unpacked zip: the folder itself or the one folder in it that holds `marker`."""
    candidates = [folder, *sorted(child for child in folder.iterdir() if child.is_dir())]
    found = [candidate for candidate in candidates if (candidate / marker).is_file()]
    return found[0] if len(found) == 1 else None
