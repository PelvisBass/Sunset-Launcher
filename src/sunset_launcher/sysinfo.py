"""Memory readings for the warm-up page, the graphics card vendor a launch is tuned for, and the processor."""

from __future__ import annotations

import os
import sys
from contextlib import suppress
from pathlib import Path


def available_memory() -> int | None:
    """Bytes the system can give new work without swapping, or None when unknown."""
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            return None
        return None
    if sys.platform == "win32":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return None
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        try:
            if windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullAvailPhys)
        except OSError:
            return None
    return None


def _linux_children(proc: Path) -> dict[int, list[int]]:
    children: dict[int, list[int]] = {}
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="ascii", errors="replace")
            # The command name can contain spaces and parentheses, so read the fields after its last ")".
            parent = int(stat[stat.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(parent, []).append(int(entry.name))
    return children


def _windows_children() -> dict[int, list[int]]:
    import ctypes
    from ctypes import wintypes

    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return {}

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260),
        ]

    kernel32 = windll.kernel32
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return {}
    children: dict[int, list[int]] = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            children.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return children


def process_tree(root: int, proc: Path = Path("/proc")) -> list[int]:
    """A process and all its descendants, the root first.

    A Proton run is umu, then the Steam Linux Runtime container in a session of its own, then Wine and the
    layer, so the tree is followed by parent rather than by process group."""
    if sys.platform.startswith("linux"):
        children = _linux_children(proc) if proc.is_dir() else {}
    elif sys.platform == "win32":
        children = _windows_children()
    else:
        children = {}
    tree: list[int] = []
    pending = [root]
    seen: set[int] = set()
    while pending:
        pid = pending.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        tree.append(pid)
        pending.extend(child for child in children.get(pid, ()) if child != pid)
    return tree


def suspend_processes(pids: list[int], suspend: bool) -> list[int]:
    """Pause or continue processes. Returns the ones it reached.

    Windows counts suspends, so a process suspended twice needs two resumes: callers suspend each
    process once and continue exactly the ones that were suspended."""
    reached: list[int] = []
    if sys.platform == "win32":
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return reached
        call = windll.ntdll.NtSuspendProcess if suspend else windll.ntdll.NtResumeProcess
        windll.kernel32.OpenProcess.restype = ctypes.c_void_p
        for pid in pids:
            handle = windll.kernel32.OpenProcess(0x0800, False, pid)  # PROCESS_SUSPEND_RESUME
            if handle:
                try:
                    if call(ctypes.c_void_p(handle)) == 0:
                        reached.append(pid)
                finally:
                    windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
        return reached
    import signal

    for pid in pids:
        try:
            os.kill(pid, signal.SIGSTOP if suspend else signal.SIGCONT)
            reached.append(pid)
        except (ProcessLookupError, PermissionError):
            pass
    return reached


def process_tree_memory(root: int, proc: Path = Path("/proc")) -> int | None:
    """Resident bytes of a Linux process and all its descendants, or None where unsupported."""
    if not sys.platform.startswith("linux") or not proc.is_dir():
        return None
    page = os.sysconf("SC_PAGE_SIZE")
    total = 0
    found = False
    for pid in process_tree(root, proc):
        try:
            total += int((proc / str(pid) / "statm").read_text(encoding="ascii").split()[1]) * page
            found = True
        except (OSError, ValueError, IndexError):
            pass
    return total if found else None


GPU_VENDORS = {"0x10de": "nvidia", "0x1002": "amd"}


def gpu_vendor(drm: Path = Path("/sys/class/drm")) -> str:
    """"nvidia" or "amd" for the graphics cards Linux lists (NVIDIA first: a laptop's discrete card is the one games
    run on), or "" when neither is found or the system is not Linux."""
    if not sys.platform.startswith("linux"):
        return ""
    found = set()
    try:
        for vendor in drm.glob("card*/device/vendor"):
            with suppress(OSError):
                found.add(GPU_VENDORS.get(vendor.read_text(encoding="ascii").strip().lower(), ""))
    except OSError:
        return ""
    return next((name for name in ("nvidia", "amd") if name in found), "")


# Windows' class of display adapters, whose numbered keys hold each installed card's driver and its PCI ids.
DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def card_vendor() -> str:
    """"nvidia" or "amd" for the graphics cards installed, on Linux and on Windows (NVIDIA first, as gpu_vendor);
    "" when neither is found. It picks the zip a layer's release has for the card."""
    if not sys.platform.startswith("win"):
        return gpu_vendor()
    found = set()
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DISPLAY_CLASS) as adapters:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(adapters, index)
                except OSError:
                    break
                index += 1
                with suppress(OSError), winreg.OpenKey(adapters, name) as adapter:
                    device = str(winreg.QueryValueEx(adapter, "MatchingDeviceId")[0]).lower()
                    found.update(vendor for code, vendor in (("ven_10de", "nvidia"), ("ven_1002", "amd")) if code in device)
    except (ImportError, OSError):
        return ""
    return next((name for name in ("nvidia", "amd") if name in found), "")


# What a build for AMD Zen 5 (-C target-cpu=znver5, Ryzen 9000 and later) uses beyond x86-64-v3, as /proc/cpuinfo
# names it. Zen 4 (Ryzen 7000, also AM5) has AVX-512 but not VP2INTERSECT or VEX AVX-VNNI, so it is left out.
ZEN5_FLAGS = frozenset({"avx512f", "avx512bw", "avx512vl", "avx512_vp2intersect", "avx_vnni", "movdiri"})
# Windows' IsProcessorFeaturePresent: AVX-512F, with the system saving its registers.
PF_AVX512F_INSTRUCTIONS_AVAILABLE = 41


def cpu_variant(cpuinfo: Path = Path("/proc/cpuinfo")) -> str:
    """"znver5" on an AMD Zen 5 processor (family 1Ah with Zen 5's instructions), else "". It picks the build a layer
    ships for that processor."""
    if sys.platform.startswith("linux"):
        try:
            text = cpuinfo.read_text(encoding="ascii", errors="replace")
        except OSError:
            return ""
        fields: dict[str, str] = {}
        for line in text.splitlines():
            if not line.strip():
                break  # The first processor's block is enough.
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
        amd = fields.get("vendor_id") == "AuthenticAMD" and fields.get("cpu family") == "26"
        return "znver5" if amd and ZEN5_FLAGS <= set(fields.get("flags", "").split()) else ""
    if sys.platform == "win32":
        # "AMD64 Family 26 Model 68 Stepping 0, AuthenticAMD"; the build itself checks the rest when it starts.
        identifier = os.environ.get("PROCESSOR_IDENTIFIER", "")
        if "AuthenticAMD" not in identifier or " Family 26 " not in f" {identifier} ":
            return ""
        try:
            import ctypes

            present = ctypes.windll.kernel32.IsProcessorFeaturePresent(PF_AVX512F_INSTRUCTIONS_AVAILABLE)
        except (AttributeError, OSError):
            return ""
        return "znver5" if present else ""
    return ""
