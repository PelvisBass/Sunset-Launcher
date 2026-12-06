"""What to install for a missing build tool, and the command that installs it on this system."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Distro:
    """A Linux distribution as /etc/os-release names it, and the package family whose names and installer it uses."""

    name: str
    family: str  # "arch", "fedora", "debian", "suse" or "" when unknown


# Each family's installer, given the packages to add.
INSTALLERS = {
    "arch": "sudo pacman -S --needed {}",
    "fedora": "sudo dnf install {}",
    "debian": "sudo apt install {}",
    "suse": "sudo zypper install {}",
}

# Packages per family for each tool the launcher checks for. None: the distribution does not package it, so
# INSTEAD gives the command that installs it some other way.
PACKAGES: dict[str, dict[str, str | None]] = {
    "git": {"arch": "git", "fedora": "git", "debian": "git", "suse": "git"},
    "cargo": {"arch": "rustup", "fedora": "rustup", "debian": "rustup", "suse": "rustup"},
    "rustc": {"arch": "rustup", "fedora": "rustup", "debian": "rustup", "suse": "rustup"},
    "rustup": {"arch": "rustup", "fedora": "rustup", "debian": "rustup", "suse": "rustup"},
    "cargo-xwin": {"arch": None, "fedora": None, "debian": None, "suse": None},
    "clang-cl": {"arch": "clang", "fedora": "clang", "debian": "clang", "suse": "clang"},
    "lld-link": {"arch": "lld", "fedora": "lld", "debian": "lld", "suse": "lld"},
    "llvm-lib": {"arch": "llvm", "fedora": "llvm", "debian": "llvm", "suse": "llvm"},
    "dxc": {"arch": "directx-shader-compiler", "fedora": "directx-shader-compiler", "debian": None, "suse": None},
    "cc": {"arch": "gcc", "fedora": "gcc", "debian": "build-essential", "suse": "gcc"},
    "make": {"arch": "make", "fedora": "make", "debian": "make", "suse": "make"},
    "ninja": {"arch": "ninja", "fedora": "ninja-build", "debian": "ninja-build", "suse": "ninja"},
    "flex": {"arch": "flex", "fedora": "flex", "debian": "flex", "suse": "flex"},
    "bison": {"arch": "bison", "fedora": "bison", "debian": "bison", "suse": "bison"},
    "glslangValidator": {"arch": "glslang", "fedora": "glslang", "debian": "glslang-tools", "suse": "glslang-devel"},
    "python3": {"arch": "python", "fedora": "python3", "debian": "python3-venv", "suse": "python3"},
    "bash": {"arch": "bash", "fedora": "bash", "debian": "bash", "suse": "bash"},
    "curl": {"arch": "curl", "fedora": "curl", "debian": "curl", "suse": "curl"},
    "tar": {"arch": "tar", "fedora": "tar", "debian": "tar", "suse": "tar"},
    "unzip": {"arch": "unzip", "fedora": "unzip", "debian": "unzip", "suse": "unzip"},
    "xz": {"arch": "xz", "fedora": "xz", "debian": "xz-utils", "suse": "xz"},
    "systemd-run": {"arch": "systemd", "fedora": "systemd", "debian": "systemd", "suse": "systemd"},
    "unshare": {"arch": "util-linux", "fedora": "util-linux", "debian": "util-linux", "suse": "util-linux"},
    "widl": {"arch": "wine", "fedora": "wine-devel", "debian": "wine64-tools", "suse": "wine-devel"},
    "x86_64-w64-mingw32-gcc": {
        "arch": "mingw-w64-gcc", "fedora": "mingw64-gcc", "debian": "gcc-mingw-w64-x86-64", "suse": "mingw64-cross-gcc",
    },
    "x86_64-w64-mingw32-strip": {
        "arch": "mingw-w64-binutils", "fedora": "mingw64-binutils", "debian": "binutils-mingw-w64-x86-64",
        "suse": "mingw64-cross-binutils",
    },
}
# Tools no distribution here packages, or that live outside the package manager.
INSTEAD = {
    "cargo-xwin": "cargo install --locked cargo-xwin",
    "dxc": "Download dxc from https://github.com/microsoft/DirectXShaderCompiler/releases and put its bin folder "
           "on PATH (or name the program in DXC)",
}
# What a tool is called in a message, when its command name says little.
NAMES = {"dxc": "DirectX Shader Compiler (dxc)", "cc": "a C compiler (cc)", "clang-cl": "LLVM's clang-cl",
         "lld-link": "LLVM's lld-link", "llvm-lib": "LLVM's llvm-lib", "cargo": "Rust (cargo)", "rustc": "Rust (rustc)"}
# After rustup is installed from a package, it still needs a toolchain.
RUSTUP_FIRST = "rustup default stable"

# Windows: what winget installs, by tool.
WINGET = {
    "git": "winget install --id Git.Git -e",
    "cargo": "winget install --id Rustlang.Rustup -e",
    "rustc": "winget install --id Rustlang.Rustup -e",
    "rustup": "winget install --id Rustlang.Rustup -e",
    "rust": "winget install --id Rustlang.Rustup -e",
    # The C++ workload and the Windows SDK, as the launcher's own install of them adds.
    "visual studio c++ build tools": "winget install --id Microsoft.VisualStudio.BuildTools -e --override "
                                     '"--passive --wait --add Microsoft.VisualStudio.Workload.VCTools '
                                     '--includeRecommended"',
}

_FAMILIES = (
    ("arch", ("arch", "cachyos", "manjaro", "endeavouros", "garuda", "artix", "steamos")),
    ("fedora", ("fedora", "rhel", "centos", "nobara", "bazzite", "ultramarine")),
    ("debian", ("debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin", "kali", "neon")),
    ("suse", ("opensuse", "suse", "opensuse-tumbleweed", "opensuse-leap", "sles")),
)


def _os_release(path: Path) -> dict[str, str]:
    values = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return values
    for line in lines:
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip().strip("\"'")
    return values


def linux_distro(os_release: Path = Path("/etc/os-release")) -> Distro:
    """This Linux distribution, by its ID or, for a derivative, the ID_LIKE it names."""
    values = _os_release(os_release)
    if not values and os_release == Path("/etc/os-release"):
        values = _os_release(Path("/usr/lib/os-release"))
    name = values.get("PRETTY_NAME") or values.get("NAME") or "Linux"
    ids = [values.get("ID", "").lower(), *values.get("ID_LIKE", "").lower().split()]
    for family, members in _FAMILIES:
        if any(identifier in members or (family == "suse" and identifier.startswith("opensuse"))
               for identifier in ids if identifier):
            return Distro(name, family)
    return Distro(name, "")


def _tool_key(tool: str) -> str:
    # The launcher's own messages name some tools at length.
    if tool.startswith("DirectX Shader Compiler"):
        return "dxc"
    if tool.startswith("MinGW-w64"):
        return "x86_64-w64-mingw32-gcc"
    return tool


def install_commands(tools: Iterable[str], distro: Distro | None = None) -> list[str]:
    """Commands that install these tools here: one package manager line, then anything installed another way."""
    keys = list(dict.fromkeys(_tool_key(tool) for tool in tools))
    if sys.platform == "win32":
        return list(dict.fromkeys(WINGET.get(key.lower()) or INSTEAD[key] for key in keys
                                  if key.lower() in WINGET or key == "dxc"))
    distro = distro or linux_distro()
    packages: list[str] = []
    other: list[str] = []
    for key in keys:
        package = PACKAGES.get(key, {}).get(distro.family) if distro.family else None
        if not distro.family and key in PACKAGES and PACKAGES[key]["arch"]:
            # An unknown distribution: the usual package name is the closest guess.
            package = PACKAGES[key]["arch"]
        if package:
            packages.append(package)
        elif key in INSTEAD:
            other.append(INSTEAD[key])
    commands = []
    if packages:
        joined = " ".join(dict.fromkeys(packages))
        commands.append(INSTALLERS[distro.family].format(joined) if distro.family else
                        f"Install with your package manager: {joined}")
    if "rustup" in packages:
        commands.append(RUSTUP_FIRST)
    commands.extend(dict.fromkeys(other))
    return commands


def describe_missing(tools: Iterable[str], distro: Distro | None = None) -> str:
    """A message naming what is missing and how to install it here."""
    tools = list(dict.fromkeys(tools))
    names = ", ".join(NAMES.get(_tool_key(tool), tool) for tool in tools)
    commands = install_commands(tools, distro)
    if not commands:
        return f"Missing: {names}."
    if sys.platform == "win32":
        where = "Windows"
    else:
        where = (distro or linux_distro()).name
    return f"Missing: {names}.\nTo install on {where}, run:\n" + "\n".join(f"  {command}" for command in commands)
