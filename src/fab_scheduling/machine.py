"""Named facts about the computer, and how much it can take at the moment. Host name, user name and paths never enter a result file."""
from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path


def output(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def environment() -> dict:
    facts = {"system": f"{platform.system()} {platform.machine()}", "python": platform.python_version()}
    if sys.platform == "darwin":
        for name, key in (("processor", "machdep.cpu.brand_string"), ("model", "hw.model"), ("memory_gb", "hw.memsize"), ("performance_cores", "hw.perflevel0.physicalcpu"), ("efficiency_cores", "hw.perflevel1.physicalcpu")):
            if value := output("sysctl", "-n", key).strip():  # a virtual Mac does not report all of these
                facts[name] = int(value) if value.isdigit() else value
        facts["macos"] = platform.mac_ver()[0]
        if "memory_gb" in facts:
            facts["memory_gb"] = round(facts["memory_gb"] / 2**30)
    else:
        facts |= {"processor": platform.processor(), "memory_gb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)}
    return {**facts, "ortools": metadata.version("ortools")}


def commit() -> str:
    """The version of the code, with a note if files were changed since."""
    root = str(Path(__file__).resolve().parents[2])
    number = output("git", "-C", root, "rev-parse", "HEAD").strip()
    changed = output("git", "-C", root, "status", "--porcelain", "--", "src", "benchmarks", "pyproject.toml")
    return (number or "unknown") + (" with local changes" if changed else "")


def thermal_state() -> int | None:
    """macOS: 0 nominal, 1 fair, 2 serious, 3 critical. None on other systems."""
    if sys.platform != "darwin":
        return None
    library, token, state = ctypes.CDLL(None), ctypes.c_int(), ctypes.c_uint64()
    if library.notify_register_check(b"com.apple.system.thermalpressurelevel", ctypes.byref(token)):
        return None
    failed = library.notify_get_state(token, ctypes.byref(state))
    library.notify_cancel(token)
    return None if failed else state.value


def on_mains() -> bool | None:
    """Is the Mac connected to power? None on other systems."""
    battery = output("pmset", "-g", "batt")
    return "'AC Power'" in battery if battery else None


def free_memory() -> int | None:
    """Percent of the memory that macOS or Linux could still give away. None if unknown."""
    if sys.platform == "darwin":
        value = output("sysctl", "-n", "kern.memorystatus_level").strip()
        return int(value) if value.isdigit() else None
    try:
        lines = dict(line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
        return round(100 * int(lines["MemAvailable"].split()[0]) / int(lines["MemTotal"].split()[0]))
    except (OSError, KeyError, ValueError):
        return None


def swap_mb() -> float | None:
    """Swap space in use. Only macOS."""
    text = output("sysctl", "-n", "vm.swapusage")
    return float(text.split("used =")[1].split("M")[0]) if "used =" in text else None


def memory_of(process: int) -> float:
    """MB of physical memory of a process and all of its children."""
    table = [line.split() for line in output("ps", "-axo", "pid=,ppid=,rss=").splitlines()]
    children, size = {}, {}
    for pid, parent, rss in table:
        children.setdefault(int(parent), []).append(int(pid))
        size[int(pid)] = int(rss)
    total, waiting = 0, [process]
    while waiting:
        pid = waiting.pop()
        total += size.get(pid, 0)
        waiting += children.get(pid, [])
    return total / 1024


def capacity(most: int, memory: int | None, heat: int | None) -> int:
    """How many experiments may run at the same time, from the free memory in percent and the thermal state."""
    allowed = most
    if memory is not None:
        allowed = min(allowed, 4 if memory >= 35 else 3 if memory >= 27 else 2 if memory >= 20 else 1 if memory >= 10 else 0)
    if heat is not None:
        allowed = min(allowed, 4 if heat <= 1 else 2 if heat == 2 else 1)
    return allowed
