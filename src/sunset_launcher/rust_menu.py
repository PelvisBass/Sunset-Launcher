"""Read the in-game F1 menu of a VIctory-style layer from its Rust source.

Each fork's F1 menu lists its rows in crates/<app>-gpu/src/host/menu.rs (`ITEMS`), with what each row says about
itself (`about_item`), and its `play` starts from the switches in apps/<app>/src/play.rs (`SETTINGS`). <app> is the
program's name: victory, darner, or whatever a fork calls itself; its switches begin with a prefix of their own
(VICTORY_, DARNER_, ...). scripts/sync_f1_menus.py writes f1_menus.py from this, and custom layers read their menu
with it when they are detected.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

# Words kept in capitals when a row's label or help is set in sentence case.
CAPITALS = {
    "AMD", "BC", "BVH", "CPU", "CPUS", "DLAA", "DLSS", "DXGI", "FG", "FPS", "FSR", "GB", "GPU", "HDR", "HDR10", "HW",
    "ID", "IME", "KB", "MB", "MFG", "MNK", "NR", "NVIDIA", "PC", "PCS", "RAM", "RR", "RT", "RTX", "SDR", "SL", "UI",
    "VRAM", "XBOX", "TV", "UAV", "WC", "OSD", "HUD", "API", "LOD", "BCPACK", "ESC", "PIX", "NIS",
}
NAMES = {
    "ENGLISH": "English", "WINDOWS": "Windows", "DUALSENSE": "DualSense", "MICROSOFT": "Microsoft",
    "STREAMLINE": "Streamline", "SERIES": "Series", "GEFORCE": "GeForce", "XBOX": "Xbox", "STEAM": "Steam",
}
# The prefixes of the forks the catalog knows, read when no other is given.
KNOWN_PREFIXES = ("VICTORY_", "DARNER_")


def uncommented(text: str) -> str:
    """Rust source without its // comments (outside strings)."""
    out, quoted, i = [], False, 0
    while i < len(text):
        c = text[i]
        if quoted:
            if c == "\\":
                out.append(text[i:i + 2])
                i += 2
                continue
            quoted = c != '"'
        elif c == '"':
            quoted = True
        elif text.startswith("//", i):
            i = text.find("\n", i)
            if i < 0:
                break
            continue
        out.append(c)
        i += 1
    return "".join(out)


def strings(text: str) -> list[str]:
    found = []
    for s in re.findall(r'"((?:[^"\\]|\\.)*)"', uncommented(text)):
        try:
            found.append(ast.literal_eval(f'"{s}"'))
        except (SyntaxError, ValueError):
            found.append(s)
    return found


def _pairs(text: str) -> tuple[tuple[str, str], ...]:
    found = strings(text)
    return tuple(zip(found[0::2], found[1::2]))


def sentence(text: str) -> str:
    """UPPER CASE MENU TEXT in sentence case, with acronyms, sizes and keys kept."""
    def word(match: re.Match[str]) -> str:
        w = match.group(0)
        if w in NAMES:
            return NAMES[w]
        if w == "A":
            return "a"
        kept = re.fullmatch(r"F\d+|[A-Z]|[A-Z]\d+|\d+[A-Z]*\d+[A-Z]*", w) and not re.fullmatch(r"\d+X\d*|\d+P|\d+MS", w)
        if w in CAPITALS or kept:
            return w if not re.fullmatch(r"\d+[A-Z]+", w) else w.lower()
        return w.lower()

    out = re.sub(r"[A-Za-z0-9]+", word, text)
    out = re.sub(r"(\d)X(\d)", r"\1x\2", out)
    # Each sentence starts with a capital.
    return re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)


def _block(source: str, start: str) -> str:
    at = source.index(start)
    depth, i = 0, source.index("[", source.index("=", at))
    for j in range(i, len(source)):
        depth += {"[": 1, "]": -1}.get(source[j], 0)
        if depth == 0:
            return source[i:j + 1]
    raise ValueError(f"no end to {start}")


def menu_source(checkout: Path, app: str | None = None) -> tuple[str, Path] | None:
    """The program's name and its menu.rs, when the checkout has a VIctory-style F1 menu."""
    names = [app] if app else sorted(path.name for path in (checkout / "apps").glob("*") if path.is_dir())
    for name in names:
        menu = checkout / f"crates/{name}-gpu/src/host/menu.rs"
        if menu.is_file():
            return name, menu
    return None


def read_menu(checkout: Path, app: str | None = None, prefixes: tuple[str, ...] = KNOWN_PREFIXES) -> dict:
    """The F1 menu's rows: {"revision", "rows"}, each row (switch, label, values as (value, label), the value `play`
    starts with or "", what the menu says about it)."""
    found = menu_source(checkout, app)
    if found is None:
        raise ValueError(f"{checkout} has no crates/<app>-gpu/src/host/menu.rs")
    name, menu_path = found
    switch = "(?:" + "|".join(re.escape(prefix.rstrip("_")) for prefix in prefixes) + r")_[A-Z0-9_]+"
    menu = menu_path.read_text(encoding="utf-8", errors="replace")
    play_path = checkout / f"apps/{name}/src/play.rs"
    play = play_path.read_text(encoding="utf-8", errors="replace") if play_path.is_file() else ""
    names = dict(re.findall(rf'^\s*(?:pub(?:\([a-z]+\))? )?const ([A-Z_0-9]+): &str = "({switch})";', menu, re.M))
    # A constant naming another module's (`const SHARPEN: &str = crate::sharpen::SWITCH;`).
    source = menu_path.parents[1]
    for constant, module, other in re.findall(r"^\s*const ([A-Z_0-9]+): &str = crate::([a-z_:]+)::([A-Z_0-9]+);", menu, re.M):
        path = source.joinpath(*module.split("::"))
        for candidate in (path.with_suffix(".rs"), path / "mod.rs"):
            if candidate.is_file() and (found_switch := re.search(
                    rf'const {other}: &str = "({switch})";', candidate.read_text(encoding="utf-8", errors="replace"))):
                names[constant] = found_switch.group(1)
                break
    value_sets = {
        key: _pairs(body)
        for key, body in re.findall(r"^\s*const ([A-Z_0-9]+): &\[\(&str, &str\)\] = &(\[.*?\]);", menu, re.M | re.S)
    }
    defaults: dict[str, str] = {}
    if "const SETTINGS" in play:
        defaults = dict(_pairs(_block(play, "const SETTINGS")))
    # What each row says about itself, by its switch or the constant naming it.
    about: dict[str, str] = {}
    if "fn about_item" in menu:
        body = menu[menu.index("fn about_item"):]
        end = body.find("\n}\n")
        body = body[:end] if end >= 0 else body
        for key, lines in re.findall(rf'^\s*("{switch}"|[A-Z_0-9]+)\s*=>\s*(\[.*?\]),', body, re.M | re.S):
            var = key.strip('"') if key.startswith('"') else names.get(key, key)
            about[var] = " ".join(s for s in strings(lines) if s)

    rows = []
    items = uncommented(_block(menu, "const ITEMS"))
    for match in re.finditer(
        rf'(#\[cfg[^\]]*\]\s*)?Item\s*\{{\s*var:\s*("{switch}"|[A-Z_0-9]+),\s*label:\s*"([^"]*)",\s*'
        r'values:\s*(.*?),\s*live:\s*(?:true|false),?\s*\}', items, re.S,
    ):
        # A row only some builds have (a feature) is left out.
        if match.group(1):
            continue
        key, label, values = match.group(2, 3, 4)
        var = key.strip('"') if key.startswith('"') else names.get(key)
        if var is None:
            continue
        values = value_sets[values] if values in value_sets else _pairs(values)
        rows.append((var, sentence(label), tuple((v, sentence(text)) for v, text in values), defaults.get(var, ""),
                     sentence(about.get(var, ""))))
    try:
        revision = subprocess.run(
            ["git", "-C", str(checkout), "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, check=False,
        ).stdout.strip()
    except OSError:
        revision = ""
    return {"revision": revision, "rows": tuple(rows)}


def settings_file(checkout: Path, app: str) -> str:
    """Where the menu saves its rows, under %LOCALAPPDATA%: "<folder>/<file>", or "" when the source does not say."""
    found = menu_source(checkout, app)
    if found is None:
        return ""
    text = found[1].read_text(encoding="utf-8", errors="replace")
    match = re.search(r'LOCALAPPDATA"\)\.map\(\|\w+\|\s*\w+\.join\("([^"]+)"\)\.join\("([^"]+)"\)\)', text)
    return f"{match.group(1)}/{match.group(2)}" if match else ""
