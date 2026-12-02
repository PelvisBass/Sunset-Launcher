"""Write src/sunset_launcher/f1_menus.py from the F1 menus of the VIctory-NVIDIA family.

Each fork's in-game F1 menu lists its rows in crates/<name>-gpu/src/host/menu.rs (`ITEMS`), with what each row
says about itself (`about_item`), and its `play` starts from the switches in apps/<name>/src/play.rs (<name>: victory,
or darner for VIctory-NVIDIA since its rename, whose switches begin DARNER_)
(`SETTINGS`). The launcher offers every row as a game setting, so this reads them from a checkout of each fork:

    python3 scripts/sync_f1_menus.py nvidia=<checkout> tuff=<checkout> ...

Only the named forks are replaced; the others stay as they are in the file.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "src" / "sunset_launcher" / "f1_menus.py"

# Words kept in capitals when a row's label or help is set in sentence case.
CAPITALS = {
    "AMD", "BC", "BVH", "CPU", "CPUS", "DLAA", "DLSS", "DXGI", "FG", "FPS", "FSR", "GB", "GPU", "HDR", "HDR10", "HW",
    "ID", "IME", "KB", "MB", "MFG", "MNK", "NR", "NVIDIA", "PC", "PCS", "RAM", "RR", "RT", "RTX", "SDR", "SL", "UI",
    "VRAM", "XBOX", "TV", "UAV", "WC", "OSD", "HUD", "API", "LOD", "BCPACK", "ESC", "PIX", "NIS",
}
# A switch's name: VIctory's forks begin them VICTORY_, Darner DARNER_.
SWITCH = r"(?:VICTORY|DARNER)_[A-Z0-9_]+"
NAMES = {
    "ENGLISH": "English", "WINDOWS": "Windows", "DUALSENSE": "DualSense", "MICROSOFT": "Microsoft",
    "STREAMLINE": "Streamline", "SERIES": "Series", "GEFORCE": "GeForce", "XBOX": "Xbox", "STEAM": "Steam",
}


def _uncommented(text: str) -> str:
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


def _strings(text: str) -> list[str]:
    return [ast.literal_eval(f'"{s}"') for s in re.findall(r'"((?:[^"\\]|\\.)*)"', _uncommented(text))]


def _pairs(text: str) -> tuple[tuple[str, str], ...]:
    found = _strings(text)
    return tuple(zip(found[0::2], found[1::2], strict=True))


def _sentence(text: str) -> str:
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


def read_fork(checkout: Path) -> dict:
    name = next(n for n in ("victory", "darner") if (checkout / "apps" / n / "src/play.rs").is_file())
    menu = (checkout / f"crates/{name}-gpu/src/host/menu.rs").read_text(encoding="utf-8")
    play = (checkout / f"apps/{name}/src/play.rs").read_text(encoding="utf-8")
    names = dict(re.findall(rf'^(?:pub\(crate\) )?const ([A-Z_0-9]+): &str = "({SWITCH})";', menu, re.M))
    # A constant naming another module's (`const SHARPEN: &str = crate::sharpen::SWITCH;`).
    source = checkout / f"crates/{name}-gpu/src"
    for constant, module, other in re.findall(r"^const ([A-Z_0-9]+): &str = crate::([a-z_:]+)::([A-Z_0-9]+);", menu, re.M):
        path = source.joinpath(*module.split("::"))
        for candidate in (path.with_suffix(".rs"), path / "mod.rs"):
            if candidate.is_file() and (found := re.search(
                    rf'const {other}: &str = "({SWITCH})";', candidate.read_text(encoding="utf-8"))):
                names[constant] = found.group(1)
                break
    value_sets = {
        name: _pairs(body) for name, body in re.findall(r"^const ([A-Z_0-9]+): &\[\(&str, &str\)\] = &(\[.*?\]);", menu, re.M | re.S)
    }
    defaults = dict(_pairs(_block(play, "const SETTINGS")))
    # What each row says about itself, by its switch or the constant naming it.
    about: dict[str, str] = {}
    if "fn about_item" in menu:
        body = menu[menu.index("fn about_item"):]
        body = body[:body.index("\n}\n")]
        for key, lines in re.findall(rf'^\s*("{SWITCH}"|[A-Z_0-9]+)\s*=>\s*(\[.*?\]),', body, re.M | re.S):
            var = key.strip('"') if key.startswith('"') else names.get(key, key)
            about[var] = " ".join(s for s in _strings(lines) if s)

    rows = []
    items = _uncommented(_block(menu, "const ITEMS"))
    for match in re.finditer(
        rf'(#\[cfg[^\]]*\]\s*)?Item\s*\{{\s*var:\s*("{SWITCH}"|[A-Z_0-9]+),\s*label:\s*"([^"]*)",\s*'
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
        rows.append((var, _sentence(label), tuple((v, _sentence(l)) for v, l in values), defaults.get(var, ""),
                     _sentence(about.get(var, ""))))
    revision = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, check=False,
    ).stdout.strip()
    return {"revision": revision, "rows": tuple(rows)}


def main(argv: list[str]) -> None:
    namespace: dict = {}
    if OUTPUT.exists():
        exec(compile(OUTPUT.read_text(encoding="utf-8"), str(OUTPUT), "exec"), namespace)
    menus = dict(namespace.get("MENUS", {}))
    for arg in argv:
        name, _, path = arg.partition("=")
        menus[name] = read_fork(Path(path))
    with OUTPUT.open("w", encoding="utf-8") as out:
        out.write('"""The F1 menu rows of the VIctory-NVIDIA family, read from each fork by scripts/sync_f1_menus.py.\n\n')
        out.write("Each row: the switch it saves, its label, its values as (value, label), the value `play` starts\n")
        out.write('with ("" when it sets none), and what the menu says about it. Generated: run the script again to update.\n"""\n\n')
        out.write("MENUS = {\n")
        for name in sorted(menus):
            menu = menus[name]
            out.write(f"    {name!r}: {{\n        \"revision\": {menu['revision']!r},\n        \"rows\": (\n")
            for row in menu["rows"]:
                out.write(f"            {row!r},\n")
            out.write("        ),\n    },\n")
        out.write("}\n")


if __name__ == "__main__":
    main(sys.argv[1:])
