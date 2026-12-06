"""Custom layers: saved as JSON in the data folder, and looked over before their first build.

A custom layer is a Project like the catalog's, with custom=True. Its file (custom/<key>.json) holds the project and
its recipes field by field, so a later launcher reads what an earlier one wrote: fields it does not know are left out,
and fields a file does not have take their defaults.
"""

from __future__ import annotations

import json
import re
import types
from dataclasses import MISSING, dataclass, fields, is_dataclass, replace
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from .catalog import Project
from .detect import walk

FORMAT = 1


def to_data(value: Any) -> Any:
    """A dataclass as JSON-ready data, leaving out fields at their default."""
    if is_dataclass(value):
        out = {}
        for item in fields(value):
            current = getattr(value, item.name)
            default = item.default if item.default is not MISSING else (
                item.default_factory() if item.default_factory is not MISSING else MISSING)
            if default is MISSING or current != default:
                out[item.name] = to_data(current)
        return out
    if isinstance(value, dict):
        return {key: to_data(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [to_data(item) for item in value]
    return value


def _convert(kind: Any, value: Any) -> Any:
    origin = get_origin(kind)
    if kind is Any:
        return value
    if origin in (Union, types.UnionType):
        options = get_args(kind)
        if value is None and type(None) in options:
            return None
        errors = []
        for option in options:
            if option is type(None):
                continue
            try:
                return _convert(option, value)
            except (TypeError, ValueError) as error:
                errors.append(error)
        raise ValueError(f"{value!r} fits none of {kind}")
    if origin is Literal:
        if value not in get_args(kind):
            raise ValueError(f"{value!r} is not one of {get_args(kind)}")
        return value
    if origin is tuple:
        if not isinstance(value, (list, tuple)):
            raise TypeError(f"expected a list, not {value!r}")
        args = get_args(kind)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_convert(args[0], item) for item in value)
        if len(args) != len(value):
            raise ValueError(f"expected {len(args)} items, not {len(value)}")
        return tuple(_convert(arg, item) for arg, item in zip(args, value))
    if origin is dict:
        key_type, value_type = get_args(kind)
        if not isinstance(value, dict):
            raise TypeError(f"expected a table, not {value!r}")
        return {_convert(key_type, key): _convert(value_type, item) for key, item in value.items()}
    if is_dataclass(kind):
        return from_data(kind, value)
    if kind is bool:
        if not isinstance(value, bool):
            raise TypeError(f"expected true or false, not {value!r}")
        return value
    if kind in (str, int, float):
        if not isinstance(value, kind) or isinstance(value, bool):
            raise TypeError(f"expected {kind.__name__}, not {value!r}")
        return value
    raise TypeError(f"cannot read {kind}")


def from_data(cls: type, data: Any) -> Any:
    """A dataclass from what to_data made of it."""
    if not isinstance(data, dict):
        raise TypeError(f"expected a table for {cls.__name__}")
    hints = get_type_hints(cls)
    values = {}
    for item in fields(cls):
        if item.name in data:
            try:
                values[item.name] = _convert(hints[item.name], data[item.name])
            except (TypeError, ValueError) as error:
                raise ValueError(f"{cls.__name__}.{item.name}: {error}") from None
    return cls(**values)


@dataclass
class Saved:
    """A custom layer as its file holds it."""

    project: Project
    kind: str = ""
    found: tuple[str, ...] = ()
    guesses: tuple[str, ...] = ()
    # The commit detection read, and whether the user changed the recipe since.
    detected_revision: str = ""
    edited: bool = False


def folder(data: Path) -> Path:
    return data / "custom"


def path_for(data: Path, key: str) -> Path:
    return folder(data) / f"{key}.json"


def save(data: Path, saved: Saved) -> Path:
    target = path_for(data, saved.project.key)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "format": FORMAT, "kind": saved.kind, "found": list(saved.found), "guesses": list(saved.guesses),
        "detected_revision": saved.detected_revision, "edited": saved.edited,
        "project": to_data(saved.project),
    }
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(target)
    return target


def read(path: Path) -> Saved:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or not isinstance(document.get("project"), dict):
        raise ValueError("not a custom layer file")
    project = project_from_data(document["project"])
    if project.key != path.stem:
        raise ValueError(f"the file is named {path.name}, but its layer is {project.key}")
    return Saved(
        project, str(document.get("kind", "")), tuple(map(str, document.get("found", ()))),
        tuple(map(str, document.get("guesses", ()))), str(document.get("detected_revision", "")),
        bool(document.get("edited", False)),
    )


def project_from_data(data: dict) -> Project:
    project = from_data(Project, data)
    if not re.fullmatch(r"custom-[a-z0-9][a-z0-9-]*", project.key):
        raise ValueError(f"a custom layer's key must begin custom-: {project.key}")
    return replace(project, custom=True)


def load(data: Path) -> tuple[list[Saved], list[str]]:
    """Every custom layer saved, and why any file could not be read."""
    layers, problems = [], []
    for path in sorted(folder(data).glob("*.json")):
        try:
            layers.append(read(path))
        except (OSError, ValueError, TypeError) as error:
            problems.append(f"{path.name}: {error}")
    return layers, problems


def remove(data: Path, key: str) -> None:
    path_for(data, key).unlink(missing_ok=True)


# --- Looking a repository over -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    """Something a person should look at before building: "warning" for what malware does, "note" for what builds
    commonly do but runs code or fetches files all the same."""

    level: Literal["warning", "note"]
    text: str


BINARY_SUFFIXES = frozenset({".exe", ".dll", ".so", ".dylib", ".sys", ".msi", ".scr", ".node", ".pyd"})
SCRIPT_SUFFIXES = frozenset({".sh", ".bash", ".ps1", ".psm1", ".bat", ".cmd", ".py", ".rs", ".cmake", ".txt", ".js", ".vbs"})
# Patterns malware leans on, in scripts and build code.
WARNINGS = (
    (r"-enc(odedcommand)?\s+[A-Za-z0-9+/=]{20,}", "runs an encoded PowerShell command"),
    (r"FromBase64String|base64\s+(-d|--decode)|certutil\s+-decode|b64decode\s*\(", "decodes hidden (base64) data"),
    (r"(curl|wget)[^\n|]*\|\s*(sudo\s+)?(ba)?sh\b|iex\s*\(\s*(New-Object|iwr|Invoke-WebRequest)|Invoke-Expression[^\n]*(DownloadString|Invoke-WebRequest)",
     "downloads a script and runs it at once"),
    (r"Add-MpPreference|Set-MpPreference|DisableRealtimeMonitoring|netsh\s+advfirewall\s+set", "changes Windows Defender or firewall settings"),
    (r"CurrentVersion\\\\?Run\b|schtasks\s+/create|crontab\s+-|systemctl\s+--user\s+enable|\.config/autostart",
     "makes something start by itself"),
    (r"rm\s+-rf\s+(~|/|\$HOME)(\s|$)|Remove-Item[^\n]*\$env:(USERPROFILE|APPDATA)[^\n]*-Recurse|format\s+[a-z]:", "deletes the home folder or a drive"),
    (r"wallet\.dat|Login Data|User Data\\\\Default|Local Storage\\\\leveldb|discord(app)?[^\n]{0,40}token",
     "reads browser, wallet or Discord data"),
    (r"(xmrig|stratum\+tcp|cryptonight|minerd)", "mentions crypto mining"),
)
NETWORK = re.compile(
    r"\b(curl|wget|Invoke-WebRequest|iwr|Invoke-RestMethod|DownloadFile|DownloadString|urllib\.request|requests\.get|"
    r"reqwest::|ureq::|attohttpc|git\s+clone|fetch\()"
)
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")


def review(root: Path, limit: int = 12) -> list[Finding]:
    """What a person should know before building this checkout: what runs while it builds, what it fetches, programs
    it comes with, and anything that looks like malware. Quick checks of the text only, not a security review."""
    findings: list[Finding] = []
    binaries: list[str] = []
    build_scripts: list[str] = []
    fetchers: dict[str, set[str]] = {}
    warned: dict[str, list[str]] = {}
    for path in walk(root, skip=frozenset({".git", "target", "node_modules", ".venv", "venv", "__pycache__"})):
        relative = path.relative_to(root).as_posix()
        suffix = path.suffix.lower()
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if suffix in BINARY_SUFFIXES:
            binaries.append(f"{relative} ({size // 1024 or 1} KB)")
            continue
        # Tests and fixtures hold samples of what they guard against, and their build code is not built.
        testing = any(re.fullmatch(r"tests?|fixtures?|evidence|docs|examples?", part) for part in path.relative_to(root).parts[:-1]) \
            or re.match(r"test_|.*_test\.", path.name)
        if not testing and (path.name == "build.rs" or (
                path.parent == root and re.fullmatch(r"(build|setup|install)\.(sh|ps1|bat|cmd|py)|CMakeLists\.txt|Makefile", path.name))):
            build_scripts.append(relative)
        if suffix not in SCRIPT_SUFFIXES and path.name not in {"Makefile", "CMakeLists.txt"} or size > 2 * 1024 * 1024:
            continue
        if testing or suffix == ".txt" and path.name != "CMakeLists.txt":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for pattern, what in WARNINGS:
            if re.search(pattern, text, re.I):
                warned.setdefault(what, []).append(relative)
        if (path.name == "build.rs" or suffix in {".sh", ".ps1", ".bat", ".cmd", ".py", ".cmake"} or path.name in {"Makefile", "CMakeLists.txt"}) \
                and NETWORK.search(text):
            hosts = {host for host in URL.findall(text) if not host.endswith(("example.com", "localhost"))}
            fetchers[relative] = hosts
    for what, paths in warned.items():
        shown = ", ".join(paths[:4]) + (f" and {len(paths) - 4} more" if len(paths) > 4 else "")
        findings.append(Finding("warning", f"Something {what}: {shown}."))
    if fetchers:
        hosts = sorted(set().union(*fetchers.values()))
        names = list(fetchers)
        findings.append(Finding("note", "Scripts that download files: " + ", ".join(names[:5])
                                + (f" and {len(names) - 5} more" if len(names) > 5 else "")
                                + (f". Addresses in them: {', '.join(hosts[:8])}" if hosts else "") + "."))
    if binaries:
        findings.append(Finding("note", f"{len(binaries)} built programs or libraries come with the source, which cannot be "
                                "read: " + ", ".join(binaries[:limit // 2]) + (" …" if len(binaries) > limit // 2 else "") + "."))
    if build_scripts:
        findings.append(Finding("note", "Code that runs while it builds: " + ", ".join(build_scripts[:limit])
                                + (f" and {len(build_scripts) - limit} more" if len(build_scripts) > limit else "") + "."))
    if (root / ".gitmodules").is_file():
        modules = re.findall(r"url\s*=\s*(\S+)", (root / ".gitmodules").read_text(encoding="utf-8", errors="replace"))
        if modules:
            findings.append(Finding("note", "Other repositories it pulls in (submodules): " + ", ".join(modules[:6]) + "."))
    return findings


_TESTING = re.compile(r"(^|/)(tests?|fixtures?|evidence|docs|examples?)/|(^|/)test_|_test\.")


def review_diff(diff: str) -> list[Finding]:
    """The same checks as review(), on the lines a diff adds: what an update brings that looks like malware, new
    downloads in build scripts, new programs that come built, and new code that runs while it builds."""
    added: dict[str, list[str]] = {}
    binaries: list[str] = []
    path = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[4:].removeprefix("b/") if line[4:] != "/dev/null" else ""
            continue
        if line.startswith("Binary files ") and line.endswith(" differ"):
            name = line.rsplit(" and ", 1)[-1].removesuffix(" differ").removeprefix("b/")
            if name != "/dev/null" and Path(name).suffix.lower() in BINARY_SUFFIXES:
                binaries.append(name)
            continue
        if path and line.startswith("+") and not line.startswith("+++"):
            added.setdefault(path, []).append(line[1:])
    findings: list[Finding] = []
    warned: dict[str, list[str]] = {}
    fetchers: dict[str, set[str]] = {}
    build_code: list[str] = []
    for name, lines in added.items():
        file = Path(name)
        if _TESTING.search(name) or (file.suffix.lower() not in SCRIPT_SUFFIXES and file.name not in {"Makefile", "CMakeLists.txt"}):
            continue
        if file.suffix.lower() == ".txt" and file.name != "CMakeLists.txt":
            continue
        text = "\n".join(lines)
        for pattern, what in WARNINGS:
            if re.search(pattern, text, re.I):
                warned.setdefault(what, []).append(name)
        builds = file.name == "build.rs" or file.suffix.lower() in {".sh", ".ps1", ".bat", ".cmd", ".py", ".cmake"} \
            or file.name in {"Makefile", "CMakeLists.txt"}
        if builds and NETWORK.search(text):
            fetchers[name] = {host for host in URL.findall(text) if not host.endswith(("example.com", "localhost"))}
        if file.name == "build.rs" or ("/" not in name and re.fullmatch(r"(build|setup|install)\.(sh|ps1|bat|cmd|py)", file.name)):
            build_code.append(name)
    for what, paths in warned.items():
        shown = ", ".join(paths[:4]) + (f" and {len(paths) - 4} more" if len(paths) > 4 else "")
        findings.append(Finding("warning", f"New code {what}: {shown}."))
    if fetchers:
        hosts = sorted(set().union(*fetchers.values()))
        findings.append(Finding("note", "New downloads in: " + ", ".join(list(fetchers)[:5])
                                + (f". Addresses: {', '.join(hosts[:8])}" if hosts else "") + "."))
    if binaries:
        findings.append(Finding("note", f"{len(binaries)} new or changed built programs or libraries, which cannot be "
                                "read: " + ", ".join(binaries[:6]) + (" …" if len(binaries) > 6 else "") + "."))
    if build_code:
        findings.append(Finding("note", "Changed code that runs while it builds: " + ", ".join(build_code[:8]) + "."))
    return findings


__all__ = [
    "Finding", "Saved", "from_data", "load", "path_for", "project_from_data", "read", "remove",
    "review", "review_diff", "save", "to_data",
]
