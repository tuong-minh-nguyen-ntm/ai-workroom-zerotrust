"""Real macOS memory metrics. Sources: `memory_pressure` (system-wide free %), `sysctl vm.swapusage`,
`sysctl kern.memorystatus_vm_pressure_level` (1 normal, 2 warn, 4 critical), psutil for CPU/disk/process RSS.
Note: process RSS of Ollama runner does NOT reflect GPU/unified-memory model weights; we report Ollama's own size_vram."""
import re
import shutil
import subprocess

import psutil

LEVELS = {1: "normal", 2: "caution", 4: "critical"}


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout
    except Exception:  # noqa: BLE001
        return ""


def swap() -> dict:
    out = _run(["sysctl", "-n", "vm.swapusage"])
    vals = dict(re.findall(r"(\w+) = ([\d.]+)M", out))
    return {k + "_mb": float(v) for k, v in vals.items()}


def pressure() -> dict:
    lvl = _run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"]).strip()
    free = re.search(r"free percentage: (\d+)%", _run(["memory_pressure"]))
    level = LEVELS.get(int(lvl), "unknown") if lvl.isdigit() else "unknown"
    return {"level": level, "free_percent": int(free.group(1)) if free else None,
            "source": "kern.memorystatus_vm_pressure_level + memory_pressure"}


def state(profile: str = "conservative") -> str:
    """normal / caution / critical. Conservative profile escalates earlier on low free% or swap use."""
    p, s = pressure(), swap()
    if p["level"] == "critical":
        return "critical"
    free = p["free_percent"] or 100
    used_swap = s.get("used_mb", 0)
    if profile == "manual":
        return p["level"] if p["level"] in ("normal", "caution") else "normal"
    crit_free, warn_free = (10, 25) if profile == "conservative" else (5, 15)
    if free < crit_free:
        return "critical"
    if p["level"] == "caution" or free < warn_free or used_swap > (1024 if profile == "conservative" else 4096):
        return "caution"
    return "normal"


def memory() -> dict:
    vm = psutil.virtual_memory()
    return {"total_gb": round(vm.total / 2**30, 1), "available_gb": round(vm.available / 2**30, 1),
            "pressure": pressure(), "swap": swap()}


def storage(path: str = "/") -> dict:
    d = shutil.disk_usage(path)
    free_gb = round(d.free / 2**30, 1)
    return {"total_gb": round(d.total / 2**30, 1), "free_gb": free_gb,
            "warning": free_gb < 70, "target_free_gb": "70-100"}


def cpu() -> dict:
    return {"percent": psutil.cpu_percent(interval=0.2), "load_avg": [round(x, 2) for x in psutil.getloadavg()],
            "cores": psutil.cpu_count()}
