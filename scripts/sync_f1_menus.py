"""Write src/sunset_launcher/f1_menus.py from the F1 menus of the VIctory-NVIDIA family.

Each fork's in-game F1 menu lists its rows in crates/<name>-gpu/src/host/menu.rs, read by sunset_launcher.rust_menu.
The launcher offers every row as a game setting, so this reads them from a checkout of each fork:

    python3 scripts/sync_f1_menus.py nvidia=<checkout> tuff=<checkout> ...

Only the named forks are replaced; the others stay as they are in the file.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "src" / "sunset_launcher" / "f1_menus.py"
sys.path.insert(0, str(ROOT / "src"))

from sunset_launcher.rust_menu import read_menu  # noqa: E402


def main(argv: list[str]) -> None:
    namespace: dict = {}
    if OUTPUT.exists():
        exec(compile(OUTPUT.read_text(encoding="utf-8"), str(OUTPUT), "exec"), namespace)
    menus = dict(namespace.get("MENUS", {}))
    for arg in argv:
        name, _, path = arg.partition("=")
        menus[name] = read_menu(Path(path))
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
