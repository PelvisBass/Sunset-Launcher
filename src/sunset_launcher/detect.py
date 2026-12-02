"""Work out how to build and launch a layer from a checkout of its repository.

Detection only reads files: it never runs the repository's code. It recognises the build system (Cargo, CMake, Meson,
Make, .NET, Python, build scripts, or a program that comes built), picks the program to launch, and reads what it can
offer as game settings:

- a Rust program's command line (clap): its launch command's switches with a fixed set of values become pickers;
- a VIctory-style F1 menu (crates/<app>-gpu/src/host/menu.rs): every row, written into the menu's file as it saves;
- the repository's own launch scripts (.cmd, .bat, .ps1, .sh) that set the layer's switches: one preset each.

What it cannot tell is left for the user to fill in before the first build.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterator

from .catalog import F1_PLAY_ROWS, Choice, Option, Project, Recipe, Step, bare_setting
from .rust_menu import CAPITALS, read_menu, settings_file

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

# Folders never read: version control, build outputs and other projects' files.
SKIPPED_DIRS = frozenset({
    ".git", "target", "build", "out", "dist", "node_modules", ".venv", "venv", "__pycache__", "deps", "vendor",
    "third_party", "external", ".cargo", "bin", "obj",
})
MAX_TEXT = 4 * 1024 * 1024
ACCENTS = ("#7fd3c6", "#f2b36b", "#c9a6f5", "#8fd16a", "#f58fa8", "#7fb6f5", "#f5d06b", "#e58ff5")
# Environment variables a layer's scripts set that belong to other programs, not to the layer.
FOREIGN_PREFIXES = (
    "VK", "DXVK", "VKD3D", "WINE", "PROTON", "RADV", "MESA", "CARGO", "RUST", "XDG", "STEAM", "LD", "PATH", "DXGI",
    "D3D12", "AMD", "NV", "GL", "SDL", "PYTHON", "PIP", "UMU", "MANGOHUD", "DISABLE", "ENABLE", "CC", "CXX", "CFLAGS",
)
LAUNCH_COMMANDS = ("play", "run", "launch", "start", "boot")


@dataclass
class Detection:
    """A detected layer: the project to save, what kind it is, and what detection found or guessed."""

    project: Project
    kind: str
    found: list[str] = field(default_factory=list)
    guesses: list[str] = field(default_factory=list)


def _read(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_TEXT:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def walk(root: Path, suffixes: tuple[str, ...] | None = None, *, skip: frozenset[str] = SKIPPED_DIRS) -> Iterator[Path]:
    """The checkout's files, outside build outputs and Git's own folder."""
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if entry.name not in skip:
                    stack.append(entry)
            elif suffixes is None or entry.suffix.lower() in suffixes:
                yield entry


# --- Cargo ---------------------------------------------------------------------------------------------------------


def _toml(text: str) -> dict:
    """A TOML file's tables, or what a small reader makes of the parts detection needs (Python 3.10 has no tomllib)."""
    if tomllib is not None:
        try:
            return tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            pass
    data: dict = {}
    table: dict = data
    text = re.sub(r"(?m)#.*$", "", text)
    for match in re.finditer(r'^\s*(\[\[?)([\w.\-"]+)\]\]?\s*$|^\s*([\w\-"]+)\s*=\s*(\[.*?\]|"[^"]*"|[^\n]*)', text, re.M | re.S):
        if match.group(2):
            path = [part.strip('"') for part in match.group(2).split(".")]
            target = data
            for part in path[:-1]:
                target = target.setdefault(part, {})
            if match.group(1) == "[[":
                target.setdefault(path[-1], []).append({})
                table = target[path[-1]][-1]
            else:
                table = target.setdefault(path[-1], {})
        else:
            key, value = match.group(3).strip('"'), match.group(4).strip()
            if value.startswith("["):
                table[key] = re.findall(r'"([^"]*)"', value)
            elif value.startswith('"'):
                table[key] = value.strip('"')
            else:
                table[key] = value
    return data


@dataclass
class CargoPackage:
    name: str
    folder: Path
    binaries: tuple[str, ...]
    text: str


def cargo_packages(root: Path) -> list[CargoPackage]:
    """The checkout's Cargo packages that make a program."""
    manifest = _toml(_read(root / "Cargo.toml"))
    folders = [root]
    for member in manifest.get("workspace", {}).get("members", []) or []:
        folders.extend(sorted(path for path in root.glob(member) if (path / "Cargo.toml").is_file()))
    packages = []
    for folder in dict.fromkeys(folders):
        text = _read(folder / "Cargo.toml")
        data = _toml(text)
        name = data.get("package", {}).get("name")
        if not isinstance(name, str):
            continue
        binaries = [entry.get("name") for entry in data.get("bin", []) if isinstance(entry, dict) and entry.get("name")]
        if not binaries and (folder / "src/main.rs").is_file():
            binaries = [name]
        if binaries:
            packages.append(CargoPackage(name, folder, tuple(binaries), text))
    return packages


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def main_package(root: Path, packages: list[CargoPackage], repository_name: str) -> CargoPackage | None:
    """The package whose program the layer is: under apps/, named like the repository, with a command line."""
    def score(package: CargoPackage) -> int:
        relative = package.folder.relative_to(root).as_posix() if package.folder != root else ""
        name = _slug(package.name)
        value = 0
        if relative.startswith("apps/"):
            value += 4
        if name and (name in _slug(repository_name) or _slug(repository_name) in name):
            value += 3
        if re.search(r"\bclap\b", package.text):
            value += 2
        if re.match(r"(tests?|tools?|xtask|bench|examples?|fixtures?)(/|$)", relative) or re.search(
                r"test|xtask|bench|smoke|fixture|tool|probe|dump", name):
            value -= 6
        if package.folder == root:
            value += 1
        return value

    return max(packages, key=score, default=None)


def _rust_sources(root: Path) -> list[Path]:
    return [path for path in walk(root, (".rs",)) if "tests" not in path.relative_to(root).parts[:1]]


def windows_target(root: Path, sources_text: str, package: CargoPackage) -> str:
    """The Windows target the repository builds for, or "" for a program of the host's."""
    toolchain = _read(root / "rust-toolchain.toml") + _read(root / "rust-toolchain") + _read(root / ".cargo/config.toml")
    if "windows-msvc" in toolchain:
        return "x86_64-pc-windows-msvc"
    if "windows-gnu" in toolchain:
        return "x86_64-pc-windows-gnu"
    workspace = _read(root / "Cargo.toml") + package.text
    if re.search(r'^\s*(windows|windows-sys|winapi)\s*=', workspace, re.M) or "#[cfg(windows)]" in sources_text:
        # A Windows program that pins no toolchain cross-builds from Linux with MinGW, which also builds C dependencies
        # written for GCC (XCL's libudis86 fails under cargo-xwin's clang-cl). One that pins MSVC gets cargo-xwin above.
        return "x86_64-pc-windows-gnu"
    return ""


# --- clap ----------------------------------------------------------------------------------------------------------


@dataclass
class Field:
    name: str
    type: str
    attrs: str
    doc: str


@dataclass
class Command:
    name: str
    fields: list[Field]
    doc: str = ""


def _match_close(text: str, start: int) -> int:
    """The index after the bracket that closes the one at start."""
    pairs = {"{": "}", "(": ")", "[": "]", "<": ">"}
    opening = text[start]
    closing = pairs[opening]
    depth, i, quoted = 0, start, False
    while i < len(text):
        c = text[i]
        if quoted:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                quoted = False
        elif c == '"':
            quoted = True
        elif c == opening:
            depth += 1
        elif c == closing:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def _items(body: str) -> Iterator[tuple[str, str, str]]:
    """A struct's or enum's members at the top level: (doc, attributes, declaration)."""
    doc: list[str] = []
    attrs: list[str] = []
    i = 0
    while i < len(body):
        if body[i].isspace() or body[i] == ",":
            i += 1
            continue
        if body.startswith("///", i):
            end = body.find("\n", i)
            end = len(body) if end < 0 else end
            doc.append(body[i + 3:end].strip())
            i = end
            continue
        if body.startswith("//", i):
            end = body.find("\n", i)
            i = len(body) if end < 0 else end
            continue
        if body.startswith("#[", i):
            end = _match_close(body, i + 1)
            attrs.append(body[i:end])
            i = end
            continue
        # A declaration: up to the next comma at the top level, or the end of a braced or bracketed variant.
        start, depth, angle = i, 0, 0
        while i < len(body):
            c = body[i]
            if c in "{([":
                i = _match_close(body, i)
                if c == "{" and depth == 0 and angle == 0:
                    break
                continue
            if c == "<":
                angle += 1
            elif c == ">" and angle and body[i - 1] != "-":
                angle -= 1
            elif c == "," and angle == 0:
                break
            i += 1
        yield " ".join(doc), " ".join(attrs), body[start:i].strip()
        doc, attrs = [], []
        i += 1


def _body(text: str, pattern: str) -> str | None:
    """The braced body of the first item matching pattern (which ends before its opening brace)."""
    match = re.search(pattern, text)
    if match is None:
        return None
    start = text.find("{", match.end() - 1)
    if start < 0:
        return None
    return text[start + 1:_match_close(text, start) - 1]


def _fields(body: str) -> list[Field]:
    out = []
    for doc, attrs, declaration in _items(body):
        match = re.match(r"(?:pub(?:\([^)]*\))?\s+)?(\w+)\s*:\s*(.+)", declaration, re.S)
        if match:
            out.append(Field(match.group(1), " ".join(match.group(2).split()), attrs, doc))
    return out


def kebab(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", name).lower()


def _hidden(attrs: str) -> bool:
    return bool(re.search(r"\bhide\s*=\s*true\b|\bskip\b", attrs)) or bool(re.search(r'#\[cfg\([^)]*feature', attrs))


def clap_commands(texts: dict[Path, str]) -> tuple[dict[str, Command], list[Field]]:
    """The program's subcommands by name, and the top-level arguments when it has none."""
    joined = "\n".join(texts.values())
    commands: dict[str, Command] = {}
    for match in re.finditer(r"#\[derive\([^)]*\bSubcommand\b[^)]*\)\][^{;]*?\benum\s+(\w+)", joined):
        body = _body(joined[match.start():], r"enum\s+\w+[^{]*\{")
        if body is None:
            continue
        for doc, attrs, declaration in _items(body):
            head = re.match(r"(\w+)\s*(.*)", declaration, re.S)
            if head is None or _hidden(attrs):
                continue
            variant, rest = head.groups()
            name = re.search(r'name\s*=\s*"([^"]+)"', attrs)
            key = name.group(1) if name else kebab(variant)
            if rest.startswith("{"):
                fields = _fields(rest[1:-1])
            elif rest.startswith("("):
                inner = rest[1:-1].strip().split("::")[-1]
                struct = _body(joined, rf"struct\s+{re.escape(inner)}\b[^{{;]*\{{")
                fields = _fields(struct) if struct is not None else []
            else:
                fields = []
            commands.setdefault(key, Command(key, fields, doc))
        if commands:
            break
    top: list[Field] = []
    if not commands:
        match = re.search(r"#\[derive\([^)]*\bParser\b[^)]*\)\][^{;]*?\bstruct\s+(\w+)", joined)
        if match:
            body = _body(joined[match.start():], r"struct\s+\w+[^{]*\{")
            top = _fields(body) if body is not None else []
    return commands, top


def _value_enum(joined: str, type_name: str) -> list[tuple[str, str]]:
    """An enum's values as clap shows them, with each one's doc comment."""
    body = _body(joined, rf"enum\s+{re.escape(type_name)}\b[^{{;]*\{{")
    if body is None:
        return []
    values = []
    for doc, attrs, declaration in _items(body):
        variant = re.match(r"\w+", declaration)
        if variant is None or _hidden(attrs):
            continue
        name = re.search(r'name\s*=\s*"([^"]+)"', attrs)
        values.append((name.group(1) if name else kebab(variant.group(0)), doc))
    return values


def _const_strings(joined: str, name: str) -> list[str]:
    match = re.search(rf"(?:const|static)\s+{re.escape(name)}\s*:[^=]*=\s*&?\s*\[(.*?)\]\s*;", joined, re.S)
    return re.findall(r'"([^"]*)"', match.group(1)) if match else []


@dataclass
class Argument:
    flag: str
    field: Field
    values: list[tuple[str, str]]
    default: str
    boolean: bool


def argument(joined: str, item: Field) -> Argument | None:
    """A switch of the command line, or None for a positional argument or one hidden."""
    attrs = item.attrs
    if "#[arg" not in attrs and "#[clap" not in attrs and "#[structopt" not in attrs:
        return None
    if _hidden(attrs) or not re.search(r"\blong\b", attrs):
        return None
    # A switch kept only so older command lines still work.
    if re.search(r"still taken|deprecated|no longer|does nothing|ignored", item.doc, re.I):
        return None
    long = re.search(r'\blong\s*=\s*"([^"]+)"', attrs)
    flag = "--" + (long.group(1) if long else item.name.replace("_", "-"))
    default = re.search(r'default_value\s*=\s*"([^"]*)"', attrs) or re.search(r"default_value_t\s*=\s*([^,\)]+)", attrs)
    default_value = default.group(1).strip() if default else ""
    kind = item.type.replace(" ", "")
    if kind == "bool":
        return Argument(flag, item, [], "", True)
    values: list[tuple[str, str]] = []
    parser = re.search(r"value_parser\s*=\s*(\[[^\]]*\]|[A-Z][A-Z0-9_]+)", attrs)
    if parser:
        text = parser.group(1)
        values = [(value, "") for value in (re.findall(r'"([^"]*)"', text) if text.startswith("[") else _const_strings(joined, text))]
    if not values:
        inner = re.sub(r"^Option<(.*)>$", r"\1", kind)
        if re.fullmatch(r"[A-Z]\w*", inner) and inner not in {"String", "PathBuf", "OsString"}:
            values = _value_enum(joined, inner)
            if default_value and "::" in default_value:
                default_value = kebab(default_value.rsplit("::", 1)[1])
    if not values and (bounds := re.search(r"\.range\((\d+)\.\.=?(\d+)\)", attrs)):
        low, high = int(bounds.group(1)), int(bounds.group(2)) - ("..=" not in bounds.group(0))
        if high - low <= 8:
            values = [(str(number), "") for number in range(low, high + 1)]
        elif re.search(r"fps|rate|cap|hz", item.name):
            # A frame cap: the common ones within its range.
            values = [(str(number), "") for number in (30, 60, 90, 120, 144, 165, 240) if low <= number <= high]
        if values and default_value and default_value not in dict(values):
            values.insert(0, (default_value, ""))
    return Argument(flag, item, values, default_value, False)


def label_of(name: str) -> str:
    words = name.replace("-", "_").split("_")
    out = [word.upper() if word.upper() in CAPITALS or len(word) == 1 else word for word in words if word]
    if out and out[0] == out[0].lower():
        out[0] = out[0].capitalize()
    return " ".join(out)


def _tip(arg: Argument) -> str:
    return f"{arg.flag}: {arg.field.doc}" if arg.field.doc else arg.flag


def argument_choice(arg: Argument) -> Choice | None:
    key = "arg_" + arg.field.name
    if arg.boolean:
        return Choice(key, label_of(arg.field.name), (Option("off", "Off"), Option("on", "On", args=(arg.flag,))),
                      tip=_tip(arg))
    if len(arg.values) < 2:
        return None
    names = [value for value, _ in arg.values]
    default = arg.default if arg.default in names else ""
    options = [Option(default or "default", f"{default} (default)" if default else "Default")]
    options += [Option(value, value, args=(arg.flag, value)) for value in names if value != default]
    docs = "; ".join(f"{value}: {doc}" for value, doc in arg.values if doc)
    return Choice(key, label_of(arg.field.name), tuple(options), tip=" ".join(filter(None, (_tip(arg), docs))))


# --- Settings -------------------------------------------------------------------------------------------------------


def setting_prefix(texts: dict[Path, str], app: str = "") -> str:
    """What the layer's own switches begin with: the most used prefix of its upper-case string constants."""
    counts: dict[str, int] = {}
    for text in texts.values():
        for prefix in re.findall(r'"([A-Z][A-Z0-9]{1,15})_[A-Z0-9_]{2,}"', text):
            counts[prefix] = counts.get(prefix, 0) + 1
    if app and counts.get(app.upper(), 0) >= 10:
        return f"{app.upper()}_"
    candidates = [(count, prefix) for prefix, count in counts.items() if prefix not in FOREIGN_PREFIXES and count >= 10]
    return f"{max(candidates)[1]}_" if candidates else ""


def _env_names(text: str) -> set[str]:
    """Environment variables a source file reads."""
    return set(re.findall(
        r'(?:env::var(?:_os)?|getenv|GetEnvironmentVariable[AW]?|environ\.get|environ\[|os\.getenv)\s*\(?\s*\[?["\']([A-Za-z_][A-Za-z0-9_]*)["\']',
        text,
    ))


@dataclass
class Script:
    path: Path
    settings: tuple[tuple[str, str], ...]


def launch_scripts(root: Path, wanted) -> list[Script]:
    """The repository's own launch scripts at its top and in scripts/ or presets/ that set the layer's switches."""
    found = []
    folders = [root, *(root / name for name in ("scripts", "presets", "launchers", "tools"))]
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            suffix = path.suffix.lower()
            if not path.is_file() or suffix not in {".cmd", ".bat", ".ps1", ".sh"}:
                continue
            # Scripts that fetch, build, set up or warm up rather than start the game.
            if re.search(r"warm|shader|precompile|build|setup|install|^get|fetch|download|backup|update|clean|env|config|test",
                         path.stem, re.I):
                continue
            text = _read(path)
            if suffix in {".cmd", ".bat"}:
                pairs = re.findall(r'(?im)^\s*(?:if\s+not\s+defined\s+\S+\s+)?set\s+"?([A-Za-z_][\w]*)=([^"\r\n&|]*)"?\s*$', text)
            elif suffix == ".ps1":
                pairs = re.findall(r'(?im)^\s*\$env:([A-Za-z_]\w*)\s*=\s*["\']?([^"\'\r\n]*)["\']?\s*$', text)
            else:
                pairs = [
                    (name, value.strip("'\""))
                    for name, value in re.findall(r'(?m)^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)=("[^"]*"|\'[^\']*\'|\S*)\s*$', text)
                ]
                pairs += [
                    (name, value.strip("'\""))
                    for line in re.findall(r"(?m)^\s*export\s+((?:[A-Z_][A-Z0-9_]*=\S+\s*){2,})$", text)
                    for name, value in re.findall(r"([A-Z_][A-Z0-9_]*)=(\S+)", line)
                ]
            settings = {}
            for name, value in pairs:
                value = value.strip()
                # A value made from the script's own variables or folders cannot be carried over.
                if wanted(name) and value and not re.search(r"[%$!`]", value):
                    settings[name] = value
            if settings:
                found.append(Script(path, tuple(settings.items())))
    return found


def _script_label(path: Path) -> str:
    return path.name


def _preset_choice(scripts: list[Script], root: Path) -> Choice | None:
    if not scripts:
        return None

    def rank(script: Script) -> tuple[int, str]:
        name = script.path.stem.lower()
        return (0 if re.search(r"play|launch|run|start", name) else 1, len(name), name)

    ordered = sorted(scripts, key=rank)
    options = [
        Option(_slug(script.path.relative_to(root).as_posix()) or "script", script.path.relative_to(root).as_posix(),
               settings=script.settings)
        for script in ordered
    ]
    options.append(Option("none", "None (the layer's own defaults)"))
    return Choice("preset", "Launch script", tuple(options), tip=(
        "The switches the repository's own launch scripts set, passed the same way. Launch options win over them."
    ))


# --- Other build systems ----------------------------------------------------------------------------------------------


def _readme(root: Path) -> str:
    for name in ("README.md", "README.MD", "Readme.md", "readme.md", "README.rst", "README.txt", "README"):
        if (root / name).is_file():
            return _read(root / name)
    return ""


def description(root: Path, fallback: str) -> str:
    """The README's first paragraph of prose, shortened."""
    text = re.sub(r"(?s)<!--.*?-->|```.*?```", "", _readme(root).lstrip("\ufeff"))
    for paragraph in re.split(r"\n\s*\n", text):
        line = " ".join(paragraph.split())
        if (not line or line.startswith(("#", "[!", "![", "<", "|", "-", "*", ">", "=", "+")) or len(line) < 30
                or re.match(r"\d+[.)]\s", line)):
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"[*_`]", "", line).strip()
        if len(line) >= 30:
            return line if len(line) <= 180 else line[:177].rsplit(" ", 1)[0] + "…"
    return fallback


def _exe_names(root: Path, text: str) -> list[str]:
    return re.findall(r"add_executable\s*\(\s*([\w\-]+)", text)


def _prebuilt(root: Path) -> list[Path]:
    """Programs that come built in the repository, where no build system is found."""
    found = [path for path in walk(root, (".exe",), skip=SKIPPED_DIRS - {"bin", "dist", "out"})]
    return sorted(found, key=lambda path: (len(path.relative_to(root).parts), -path.stat().st_size))


def _python_entry(root: Path) -> str:
    """The Python script that runs a title: one with a run, play or launch command, or the project's own main."""
    candidates = sorted(path for path in root.glob("*.py") if path.name not in {"setup.py", "build.py", "conftest.py"})
    for path in candidates:
        if re.search(r"""add_parser\(\s*["'](run|play|launch)["']""", _read(path)):
            return path.name
    for name in (f"{root.name}.py", "main.py", "launcher.py", "run.py"):
        if (root / name).is_file():
            return name
    return candidates[0].name if candidates else ""


def _python_command(root: Path, entry: str) -> tuple[str, ...]:
    text = _read(root / entry)
    verb = re.search(r"""add_parser\(\s*["'](run|play|launch)["']""", text)
    if verb:
        return ("{venv_python}", entry, verb.group(1), "{options}", "{game}")
    return ("{venv_python}", entry, "{game}", "{options}")


# --- Detection ------------------------------------------------------------------------------------------------------


def custom_key(repository: str) -> str:
    name = repository.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "layer"
    return f"custom-{slug}"


def accent(key: str) -> str:
    return ACCENTS[int(hashlib.sha1(key.encode()).hexdigest(), 16) % len(ACCENTS)]


def repository_name(repository: str) -> str:
    return repository.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1] or "Custom layer"


def base_project(repository: str, branch: str = "", key: str = "") -> Project:
    """A custom layer before detection: its address, with no recipe yet."""
    key = key or custom_key(repository)
    return Project(
        key=key, name=repository_name(repository), description="", repository=repository, setup_url=repository,
        recipes={}, game_input="file", accent=accent(key), branch=branch, custom=True,
    )


def detect(root: Path, project: Project) -> Detection:
    """Recipes for Linux and Windows from the checkout at root."""
    found: list[str] = []
    guesses: list[str] = []
    name = project.name if project.name != repository_name(project.repository) or not project.repository else repository_name(project.repository)
    about = description(root, f"Custom layer built from {project.repository or root}.")
    recipes: dict[str, Recipe]
    kind: str
    game_input = "file"
    python_front = _python_entry(root) if (root / "build.py").is_file() or (root / "requirements.txt").is_file() else ""
    if python_front and re.search(r"""add_parser\(\s*["'](run|play|launch)["']""", _read(root / python_front)):
        # A Python launcher in front of whatever it builds (TuxBox): the launcher is the program.
        recipes, kind = _detect_python(root, found, guesses)
        game_input = "either"
    elif (root / "Cargo.toml").is_file() and cargo_packages(root):
        recipes, kind = _detect_rust(root, project, found, guesses)
    elif (root / "CMakeLists.txt").is_file():
        recipes, kind = _detect_cmake(root, found, guesses)
    elif (root / "meson.build").is_file():
        recipes, kind = _detect_meson(root, found, guesses)
    elif list(root.glob("*.sln")) or list(root.glob("*.csproj")) or list(root.glob("*/*.csproj")):
        recipes, kind = _detect_dotnet(root, found, guesses)
    elif any((root / name).is_file() for name in ("requirements.txt", "pyproject.toml", "build.py", "setup.py")) and _python_entry(root):
        recipes, kind = _detect_python(root, found, guesses)
        game_input = "either"
    elif (root / "Makefile").is_file() or (root / "makefile").is_file():
        recipes, kind = _detect_make(root, found, guesses)
    elif any((root / name).is_file() for name in ("build.sh", "build.ps1", "build.cmd", "build.bat")):
        recipes, kind = _detect_scripts(root, found, guesses)
    elif prebuilt := _prebuilt(root):
        recipes, kind = _detect_prebuilt(root, prebuilt, found, guesses)
    else:
        kind = "Unknown"
        guesses.append("No build system was found. Fill in the build steps, the program and its launch command.")
        recipes = {
            host: Recipe(dependencies=(), steps=(), artifact="", command=("{artifact}", "{game}", "{options}"),
                         runtime="proton" if host == "linux" else "native")
            for host in ("linux", "windows")
        }
    if not any(recipe.choices for recipe in recipes.values()):
        guesses.append("No game settings were found. Launch options still pass switches and arguments to the layer.")
    project = replace(
        project, name=name, description=about, recipes=recipes, game_input=game_input,
        setup_url=project.repository or project.setup_url, custom=True,
    )
    return Detection(project, kind, found, guesses)


def _detect_rust(root: Path, project: Project, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    packages = cargo_packages(root)
    package = main_package(root, packages, repository_name(project.repository) or root.name)
    assert package is not None
    binary = package.binaries[0]
    sources = {path: _read(path) for path in _rust_sources(root)}
    package_sources = {path: text for path, text in sources.items() if package.folder in path.parents}
    joined = "\n".join(sources.values())
    target = windows_target(root, joined, package)
    toolchain = _read(root / "rust-toolchain.toml") + _read(root / "rust-toolchain") + _read(root / ".cargo/config.toml")
    # No pinned target: the build adds the one picked to the active toolchain itself.
    unpinned = bool(target) and "windows-" not in toolchain
    if unpinned:
        guesses.append(
            f"It pins no Windows target, so on Linux it cross-builds for {target} with MinGW-w64, which must be "
            "installed. The first build step adds that target to your Rust toolchain. If it needs MSVC instead, use "
            "cargo xwin build --target x86_64-pc-windows-msvc."
        )
    add_target = (Step(("rustup", "target", "add", target), f"Add the {target} Rust target"),) if unpinned else ()
    locked = ("--locked",) if (root / "Cargo.lock").is_file() else ()
    package_arg = ("-p", package.name) if len(packages) > 1 or package.folder != root else ()
    found.append(f"Rust program {binary}" + (f" (package {package.name})" if package.name != binary else "")
                 + (f", built for Windows ({target})" if target else ", built for this system"))
    if len(packages) > 1:
        others = ", ".join(p.name for p in packages if p is not package)
        guesses.append(f"Picked {package.name} among the programs this repository makes (also: {others}).")

    app = package.folder.name if package.folder.parent.name == "apps" else binary
    prefix = setting_prefix(sources, app)
    if prefix:
        found.append(f"Switches beginning {prefix}")
    commands, top = clap_commands(package_sources or sources)
    if not commands and not top:
        # A command line read by hand: `match args.first() { Some("run") => ... }`.
        main = _read(package.folder / "src/main.rs")
        commands = {name: Command(name, []) for name in re.findall(r'Some\("([a-z][a-z0-9-]*)"\)', main)}
    launch_name = next((name for name in LAUNCH_COMMANDS if name in commands), "")
    command_fields = commands[launch_name].fields if launch_name else top
    command: list[str] = ["{artifact}"]
    console_modes: tuple[str, ...] = ()
    settings_arg = ""
    choices: list[Choice] = []
    hints: list[str] = []
    if launch_name:
        command.append(launch_name)
        found.append(f"Launch command `{binary} {launch_name}`")
    elif commands:
        guesses.append(f"None of its commands ({', '.join(sorted(commands))}) looks like the one that starts a title: "
                       "it is started with the game as its argument.")
    positional = [item for item in command_fields if "#[arg" not in item.attrs or not re.search(r"\b(long|short)\b", item.attrs)]
    takes_game = any(re.search(r"PathBuf|String|OsString", item.type) and "last = true" not in item.attrs.replace("  ", " ")
                     for item in positional)
    if takes_game or not command_fields:
        command.append("{game}")
    for item in command_fields:
        arg = argument(joined, item)
        if arg is None:
            continue
        if item.name == "console" and arg.values:
            values = [value for value, _ in arg.values]
            default = arg.default if arg.default in values else values[0]
            console_modes = tuple(dict.fromkeys((default, *values)))
            command += ["--console", "{console_mode}"]
            continue
        if item.name == "execute" and arg.boolean:
            command.append("--execute")
            continue
        if re.search(r"NAME=VALUE|KEY=VALUE", item.attrs) or (item.name in {"set", "env", "setting", "settings"} and "Vec<" in item.type):
            settings_arg = arg.flag
            found.append(f"Switches passed as `{arg.flag} NAME=VALUE`")
            continue
        choice = argument_choice(arg)
        if choice is not None:
            choices.append(choice)
        elif not arg.boolean:
            hints.append(f"{arg.flag} {arg.default or '<value>'}")
    if choices:
        found.append(f"{len(choices)} game settings from the options of `{' '.join(filter(None, (binary, launch_name)))}`")
    command.append("{options}")

    # The VIctory family's F1 menu and the switches it reads at run time.
    menu_rows: tuple = ()
    menu_file = ""
    menu_keys: tuple[str, ...] = ()
    if prefix:
        try:
            menu = read_menu(root, app, (prefix,))
        except (ValueError, OSError):
            menu = None
        if menu and menu["rows"]:
            menu_file = settings_file(root, app)
            menu_rows = tuple(row for row in menu["rows"]
                              if bare_setting(row[0], prefix) not in F1_PLAY_ROWS and len(row[2]) > 1)
            menu_choices = rows_to_choices(menu_rows, prefix)
            choices += menu_choices
            # The menu's saves for what `play`'s own options set are cleared, so the picked options apply.
            play_rows = tuple(row[0] for row in menu["rows"] if launch_name == "play" and bare_setting(row[0], prefix) in {
                "MENU_CONSOLE", "MENU_RES", "MENU_S_RES", "MENU_DLSS", "MENU_FRAMEGEN", "MENU_FPS", "MENU_FG_TYPE",
            })
            menu_keys = tuple(dict.fromkeys((*play_rows, *(row[0] for row in menu_rows))))
            found.append(f"In-game F1 menu with {len(menu_rows)} settings"
                         + (f", saved to %LOCALAPPDATA%\\{menu_file.replace('/', chr(92))}" if menu_file else ""))
            if not menu_file:
                guesses.append("Where the F1 menu saves was not found: its settings go to the layer as switches.")
    read_names = set().union(*map(_env_names, sources.values()))
    scripts = launch_scripts(root, lambda name: name.startswith(prefix) if prefix else name in read_names)
    if preset := _preset_choice(scripts, root):
        choices.insert(0, preset)
        found.append(("Launch script presets: " if len(scripts) > 1 else "Launch script preset: ")
                     + ", ".join(script.path.name for script in scripts))

    def has(name: str) -> bool:
        return bool(prefix) and f'"{prefix}{name}"' in joined

    launch_paths = tuple((f"{prefix}{name}_DIR", folder) for name, folder in (("CACHE", "cache"), ("DATA", "data")) if has(f"{name}_DIR"))
    streamline = has("STREAMLINE_DIR")
    fidelityfx = has("FIDELITYFX_DIR")
    # A VIctory-style program (apps/<name>) keeps its shaders under <PREFIX>CACHE_DIR.
    shader_cache = app.lower() if has("CACHE_DIR") and package.folder.parent.name == "apps" else None
    warmup: dict = {}
    if "shaders" in commands and any(item.name == "jobs" for item in commands["shaders"].fields):
        warmup = dict(warmup=("{artifact}", "shaders", "{game_dir}", "{options}"), warmup_jobs_arg="--jobs", warmup_progress="count")
    elif "shaders" in commands:
        flags = tuple(f"--{name}" for name in ("precompile", "pipelines") if any(
            item.name == name and item.type == "bool" for item in commands["shaders"].fields) or f'"--{name}"' in joined)
        warmup = dict(warmup=("{artifact}", "shaders", "{game_dir}", *flags))
    elif "translate" in commands and any(item.name == "cache" for item in commands["translate"].fields):
        warmup = dict(warmup=("{artifact}", "translate", "{game_dir}", "--cache", "{options}"), warmup_jobs_arg="--jobs", warmup_progress="file")
    if "warm" in commands:
        warmup["warmup_pipelines"] = ("{artifact}", "warm", "{options}")
    if warmup:
        found.append(f"Shader warm-up with `{binary} {warmup['warmup'][1]}`"
                     + (f" and `{binary} warm`" if "warmup_pipelines" in warmup else ""))
    if streamline:
        found.append("NVIDIA DLSS files, offered for download when it builds")
    if fidelityfx:
        found.append("AMD FidelityFX files, offered for download when it builds")
    options_hint = " · ".join(filter(None, (
        f"e.g. {prefix}X=1" if prefix else "e.g. NAME=value", (" ".join(hints[:2]) if hints else ""), "other arguments",
    )))
    common = dict(
        command=tuple(command), choices=tuple(choices), menu_file=menu_file, menu_keys=menu_keys,
        setting_prefix=prefix or "VICTORY_", settings_arg=settings_arg, launch_paths=launch_paths,
        streamline=streamline, ray_reconstruction=streamline and "nvngx_dlssd" in joined, fidelityfx=fidelityfx,
        shader_cache=shader_cache, console_modes=console_modes, options_hint=options_hint, **warmup,
    )
    recipes: dict[str, Recipe] = {}
    if target:
        exe = f"{binary}.exe"
        if target.endswith("msvc"):
            linux = Recipe(
                dependencies=("cargo", "cargo-xwin", "clang-cl", "lld-link", *(("rustup",) if unpinned else ())),
                steps=add_target + (Step(("cargo", "xwin", "build", *locked, "--release", "--target", target, "--target-dir", "target",
                             *package_arg), f"Cross-compile {binary} for Windows"),),
                artifact=f"target/{target}/release/{exe}", runtime="proton", rust_target="" if unpinned else target,
                requirements=(
                    "Install Rust with rustup, then install LLVM with clang-cl and lld-link.",
                    "Run cargo install --locked cargo-xwin.",
                    f"Add the Windows target: rustup target add {target}.",
                ),
                native_d3dcompiler=bool(prefix) and "d3dcompiler" in joined.lower(),
                run_env=tuple(item for item in (
                    (f"{prefix}WINDOWS_BUILD", "22631") if has("WINDOWS_BUILD") else None,
                    (f"{prefix}LOG", "info,streamline=off") if streamline and has("LOG") else None,
                ) if item),
                **common,
            )
        else:
            linux = Recipe(
                dependencies=("cargo", *(("rustup",) if unpinned else ())),
                steps=add_target + (Step(("cargo", "build", *locked, "--release", "--target", target, "--target-dir", "target",
                                          *package_arg), f"Cross-compile {binary} for Windows"),),
                # rust_target keeps the MinGW linker check; the build skips its target check for the step above.
                artifact=f"target/{target}/release/{exe}", runtime="proton", rust_target=target,
                requirements=(
                    f"Install Rust with rustup and add the target: rustup target add {target}.",
                    "Install the POSIX-thread MinGW-w64 x86-64 toolchain.",
                ),
                **common,
            )
        windows = Recipe(
            dependencies=("cargo",),
            steps=(Step(("cargo", "build", *locked, "--release", "--target-dir", "target", *package_arg), f"Build {binary}"),),
            artifact=f"target/release/{exe}", runtime="native",
            requirements=("Install Rust with rustup, Visual Studio C++ Build Tools and the Windows SDK.",),
            **common,
        )
        recipes = {"linux": linux, "windows": windows}
    else:
        step = Step(("cargo", "build", *locked, "--release", "--target-dir", "target", *package_arg), f"Build {binary}")
        recipes = {
            "linux": Recipe(dependencies=("cargo",), steps=(step,), artifact=f"target/release/{binary}", runtime="native",
                            requirements=("Install Rust with rustup.",), **common),
            "windows": Recipe(dependencies=("cargo",), steps=(step,), artifact=f"target/release/{binary}.exe", runtime="native",
                              requirements=("Install Rust with rustup, Visual Studio C++ Build Tools and the Windows SDK.",),
                              **common),
        }
    kind = "VIctory-style layer (Rust)" if menu_rows or prefix in {"VICTORY_", "DARNER_"} else "Rust"
    return recipes, kind


def rows_to_choices(rows: tuple, prefix: str) -> list[Choice]:
    """F1 menu rows as game settings: the first option is what the layer starts with and sets nothing."""
    choices = []
    for var, label, values, default, about in rows:
        default = default if default in dict(values) else values[0][0]
        ordered = sorted(values, key=lambda pair: pair[0] != default)
        choices.append(Choice(
            bare_setting(var, prefix).lower(), label,
            tuple(Option(value or "unset", text, settings=() if value == default else ((var, value),)) for value, text in ordered),
            tip=about,
        ))
    return choices


def _windows_launch(artifact: str, **extra) -> dict:
    return dict(command=("{artifact}", "{game}", "{options}"), options_hint="Arguments for the layer", **extra)


def _detect_cmake(root: Path, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    text = _read(root / "CMakeLists.txt")
    names = _exe_names(root, text) or [root.name]
    exe = names[0]
    found.append(f"CMake project making {exe}")
    if len(names) > 1:
        guesses.append(f"Picked {exe} among the programs it makes ({', '.join(names[1:])}).")
    configure = ("cmake", "-S", ".", "-B", "build", "-DCMAKE_BUILD_TYPE=Release")
    cross = ("-DCMAKE_SYSTEM_NAME=Windows", "-DCMAKE_C_COMPILER=x86_64-w64-mingw32-gcc",
             "-DCMAKE_CXX_COMPILER=x86_64-w64-mingw32-g++", "-DCMAKE_RC_COMPILER=x86_64-w64-mingw32-windres")
    compile_step = Step(("cmake", "--build", "build", "--config", "Release", "--parallel"), f"Build {exe}")
    guesses.append("CMake puts programs where the project says: check the program's path after the first build.")
    return {
        "linux": Recipe(
            dependencies=("cmake", "x86_64-w64-mingw32-gcc"), runtime="proton",
            steps=(Step((*configure, *cross), "Configure for Windows with MinGW-w64"), compile_step),
            artifact=f"build/**/{exe}.exe", requirements=("Install CMake and the MinGW-w64 x86-64 toolchain.",),
            **_windows_launch(exe),
        ),
        "windows": Recipe(
            dependencies=("cmake",), runtime="native", steps=(Step(configure, "Configure"), compile_step),
            artifact=f"build/**/{exe}.exe", requirements=("Install CMake and Visual Studio C++ Build Tools.",),
            **_windows_launch(exe),
        ),
    }, "CMake"


def _detect_meson(root: Path, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    text = _read(root / "meson.build")
    names = re.findall(r"executable\s*\(\s*'([^']+)'", text) or [root.name]
    exe = names[0]
    found.append(f"Meson project making {exe}")
    steps = (Step(("meson", "setup", "build", "--buildtype=release"), "Configure"),
             Step(("meson", "compile", "-C", "build"), f"Build {exe}"))
    guesses.append("Meson builds a program for this system here: cross-building for Windows needs a cross file.")
    return {
        "linux": Recipe(dependencies=("meson", "ninja"), steps=steps, artifact=f"build/**/{exe}", runtime="native",
                        requirements=("Install Meson and Ninja.",), **_windows_launch(exe)),
        "windows": Recipe(dependencies=("meson", "ninja"), steps=steps, artifact=f"build/**/{exe}.exe", runtime="native",
                          requirements=("Install Meson, Ninja and Visual Studio C++ Build Tools.",), **_windows_launch(exe)),
    }, "Meson"


def _detect_dotnet(root: Path, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    projects = sorted(root.glob("*.csproj")) + sorted(root.glob("*/*.csproj"))
    exe = projects[0].stem if projects else root.name
    found.append(f".NET project {exe}")
    step = Step(("dotnet", "build", "-c", "Release"), f"Build {exe}")
    return {
        host: Recipe(dependencies=("dotnet",), steps=(step,), artifact=f"**/bin/Release/**/{exe}.exe",
                     runtime="proton" if host == "linux" else "native",
                     requirements=("Install the .NET SDK the project targets.",), **_windows_launch(exe))
        for host in ("linux", "windows")
    }, ".NET"


def _detect_python(root: Path, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    entry = _python_entry(root)
    steps = [Step(("{python}", "-m", "venv", "{venv}"), "Set up a Python environment")]
    if (root / "requirements.txt").is_file():
        steps.append(Step(("{venv_python}", "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"),
                          "Install Python dependencies"))
    elif (root / "pyproject.toml").is_file() or (root / "setup.py").is_file():
        steps.append(Step(("{venv_python}", "-m", "pip", "install", "--disable-pip-version-check", "."), "Install the project"))
    if (root / "build.py").is_file():
        steps.append(Step(("{venv_python}", "build.py"), "Run build.py"))
        found.append("Python build script build.py")
    found.append(f"Python launcher {entry}")
    command = _python_command(root, entry)
    choices = argparse_choices(_read(root / entry), command[2] if len(command) > 4 else "")
    if choices:
        found.append(f"{len(choices)} game settings from the options of `{' '.join(command[1:3])}`")
    recipe = Recipe(dependencies=(), steps=tuple(steps), artifact=entry, command=command, runtime="managed",
                    requirements=("Python 3 with venv support.",), options_hint="Arguments for the launcher",
                    choices=tuple(choices))
    return {"linux": recipe, "windows": recipe}, "Python"


def argparse_choices(text: str, verb: str) -> list[Choice]:
    """A Python launcher's switches for its run command (argparse): on/off ones and ones with a fixed set of values."""
    parser = re.search(rf"""(\w+)\s*=\s*\w+\.add_parser\(\s*["']{re.escape(verb)}["']""", text) if verb else None
    owner = parser.group(1) if parser else r"\w+"
    choices = []
    for match in re.finditer(rf"""\b{owner}\.add_argument\(\s*["'](--[\w-]+)["'](.*?)\)\s*$""", text, re.M | re.S):
        flag, rest = match.groups()
        if "SUPPRESS" in rest:
            continue
        help_text = re.search(r"""help\s*=\s*(?:\(\s*)?((?:["'][^"']*["']\s*)+)""", rest)
        tip = flag + (": " + "".join(re.findall(r"""["']([^"']*)["']""", help_text.group(1))) if help_text else "")
        name = flag.lstrip("-").replace("-", "_")
        if re.search(r"""action\s*=\s*["']store_true["']""", rest):
            choices.append(Choice(f"arg_{name}", label_of(name), (Option("off", "Off"), Option("on", "On", args=(flag,))), tip=tip))
        elif values := re.search(r"choices\s*=\s*[\[(]([^\])]*)[\])]", rest):
            names = re.findall(r"""["']([^"']*)["']""", values.group(1))
            default = re.search(r"""default\s*=\s*["']([^"']*)["']""", rest)
            first = default.group(1) if default and default.group(1) in names else ""
            options = [Option(first or "default", f"{first} (default)" if first else "Default")]
            options += [Option(value, value, args=(flag, value)) for value in names if value != first]
            if len(options) > 1:
                choices.append(Choice(f"arg_{name}", label_of(name), tuple(options), tip=tip))
    return choices


def _detect_make(root: Path, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    found.append("Makefile")
    guesses.append("Which program make builds was not found: fill in the program's path.")
    recipe = Recipe(dependencies=("make",), steps=(Step(("make", "-j"), "Build with make"),), artifact="",
                    runtime="native", **_windows_launch(""))
    return {"linux": recipe, "windows": replace(recipe)}, "Make"


def _detect_scripts(root: Path, found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    recipes = {}
    for host, names in (("linux", ("build.sh",)), ("windows", ("build.ps1", "build.cmd", "build.bat"))):
        script = next((name for name in names if (root / name).is_file()), "")
        if not script:
            continue
        command = {
            ".sh": ("bash", script), ".ps1": ("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script),
        }.get(Path(script).suffix, ("cmd", "/c", script))
        found.append(f"Build script {script}")
        recipes[host] = Recipe(dependencies=(command[0],), steps=(Step(command, f"Run {script}"),), artifact="",
                               runtime="proton" if host == "linux" else "native", **_windows_launch(""))
    guesses.append("What the build script makes was not found: fill in the program's path.")
    return recipes, "Build script"


def _detect_prebuilt(root: Path, programs: list[Path], found: list[str], guesses: list[str]) -> tuple[dict[str, Recipe], str]:
    program = programs[0].relative_to(root).as_posix()
    found.append(f"A built program in the repository: {program}")
    guesses.append("This repository has no build: the launcher runs the program it holds, which cannot be checked.")
    return {
        host: Recipe(dependencies=(), steps=(), artifact=program, runtime="proton" if host == "linux" else "native",
                     **_windows_launch(program))
        for host in ("linux", "windows")
    }, "Prebuilt program"
