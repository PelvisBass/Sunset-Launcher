"""Name what is missing and the command that installs it on each distribution."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sunset_launcher.packages import Distro, describe_missing, install_commands, linux_distro


class DistroTests(unittest.TestCase):
    def distro(self, text: str) -> Distro:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "os-release"
            path.write_text(text, encoding="utf-8")
            return linux_distro(path)

    def test_a_distribution_or_the_one_it_is_like_picks_the_package_family(self):
        self.assertEqual(self.distro('NAME="CachyOS Linux"\nPRETTY_NAME="CachyOS"\nID=cachyos\nID_LIKE=arch\n'),
                         Distro("CachyOS", "arch"))
        self.assertEqual(self.distro('PRETTY_NAME="Ubuntu 24.04 LTS"\nID=ubuntu\nID_LIKE=debian\n').family, "debian")
        self.assertEqual(self.distro('PRETTY_NAME="Linux Mint 22"\nID=linuxmint\nID_LIKE="ubuntu debian"\n').family, "debian")
        self.assertEqual(self.distro('PRETTY_NAME="Fedora Linux 43"\nID=fedora\n').family, "fedora")
        self.assertEqual(self.distro('PRETTY_NAME="Bazzite"\nID=bazzite\nID_LIKE="fedora"\n').family, "fedora")
        self.assertEqual(self.distro('PRETTY_NAME="openSUSE Tumbleweed"\nID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n').family, "suse")
        self.assertEqual(self.distro('PRETTY_NAME="NixOS 25.11"\nID=nixos\n'), Distro("NixOS 25.11", ""))
        self.assertEqual(linux_distro(Path("/nonexistent/os-release")).family, "")


@patch.object(sys, "platform", "linux")
class CommandTests(unittest.TestCase):
    def test_dxc_on_arch_is_one_pacman_line(self):
        message = describe_missing(["DirectX Shader Compiler (dxc or DXC)"], Distro("CachyOS", "arch"))
        self.assertEqual(message, "Missing: DirectX Shader Compiler (dxc).\nTo install on CachyOS, run:\n"
                                  "  sudo pacman -S --needed directx-shader-compiler")

    def test_unpackaged_tools_get_their_own_install_line(self):
        commands = install_commands(["cargo", "cargo-xwin", "clang-cl", "lld-link", "dxc"], Distro("Ubuntu", "debian"))
        self.assertEqual(commands[0], "sudo apt install rustup clang lld")
        self.assertEqual(commands[1], "rustup default stable")
        self.assertEqual(commands[2], "cargo install --locked cargo-xwin")
        self.assertIn("DirectXShaderCompiler/releases", commands[3])
        self.assertEqual(install_commands(["ninja", "xz", "git"], Distro("Fedora", "fedora")), ["sudo dnf install ninja-build xz git"])
        self.assertEqual(install_commands(["ninja"], Distro("openSUSE", "suse")), ["sudo zypper install ninja"])

    def test_an_unknown_distribution_still_names_the_packages(self):
        commands = install_commands(["git", "dxc"], Distro("NixOS", ""))
        self.assertEqual(commands[0], "Install with your package manager: git directx-shader-compiler")

    def test_windows_names_the_winget_command(self):
        with patch.object(sys, "platform", "win32"):
            message = describe_missing(["Git", "Rust"])
            build_tools = describe_missing(["Visual Studio C++ Build Tools"])
        self.assertIn("winget install --id Git.Git -e", message)
        self.assertIn("winget install --id Rustlang.Rustup -e", message)
        self.assertTrue(message.startswith("Missing: Git, Rust.\nTo install on Windows"))
        self.assertIn("Microsoft.VisualStudio.BuildTools", build_tools)
        with patch.object(sys, "platform", "win32"):
            self.assertIn("DirectXShaderCompiler/releases", describe_missing(["DirectX Shader Compiler (dxc or DXC)"]))
