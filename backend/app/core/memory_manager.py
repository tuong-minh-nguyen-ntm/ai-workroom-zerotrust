"""Real macOS telemetry: RAM (Unified Memory 48GB), real-time Apple Silicon SoC temperature via IOKit IOHIDEventSystem,
SSD used/free storage, memory_pressure and swap usage."""
import ctypes
import ctypes.util
import re
import shutil
import subprocess

import psutil

LEVELS = {1: "normal", 2: "caution", 4: "critical"}

# Load IOKit & CoreFoundation once for sub-millisecond Apple Silicon thermal sensor reads
try:
    _iokit = ctypes.cdll.LoadLibrary(ctypes.util.find_library("IOKit"))
    _cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
    _iokit.IOHIDEventSystemClientCreate.argtypes = [ctypes.c_void_p]
    _iokit.IOHIDEventSystemClientCreate.restype = ctypes.c_void_p
    _iokit.IOHIDEventSystemClientCopyServices.argtypes = [ctypes.c_void_p]
    _iokit.IOHIDEventSystemClientCopyServices.restype = ctypes.c_void_p
    _iokit.IOHIDServiceClientCopyEvent.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_int32, ctypes.c_int64]
    _iokit.IOHIDServiceClientCopyEvent.restype = ctypes.c_void_p
    _iokit.IOHIDEventGetFloatValue.argtypes = [ctypes.c_void_p, ctypes.c_int32]
    _iokit.IOHIDEventGetFloatValue.restype = ctypes.c_double
    _cf.CFArrayGetCount.argtypes = [ctypes.c_void_p]
    _cf.CFArrayGetCount.restype = ctypes.c_long
    _cf.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
    _cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
    _cf.CFRelease.argtypes = [ctypes.c_void_p]
    _THERMAL_OK = True
except Exception:  # noqa: BLE001
    _THERMAL_OK = False


def temperature() -> dict:
    """Read real-time Apple Silicon M4 Pro die/PMU thermal sensors (°C) via IOKit IOHIDEventSystem."""
    temps: list[float] = []
    if _THERMAL_OK:
        client = _iokit.IOHIDEventSystemClientCreate(None)
        if client:
            services = _iokit.IOHIDEventSystemClientCopyServices(client)
            if services:
                count = _cf.CFArrayGetCount(services)
                for i in range(count):
                    sc = _cf.CFArrayGetValueAtIndex(services, i)
                    ev = _iokit.IOHIDServiceClientCopyEvent(sc, 15, 0, 0)  # kIOHIDEventTypeTemperature = 15
                    if ev:
                        t = _iokit.IOHIDEventGetFloatValue(ev, 15 << 16)
                        _cf.CFRelease(ev)
                        if 15.0 < t < 115.0:
                            temps.append(t)
                _cf.CFRelease(services)
            _cf.CFRelease(client)
    if temps:
        return {
            "celsius": round(sum(temps) / len(temps), 1),
            "max_celsius": round(max(temps), 1),
            "sensors": len(temps),
            "source": "Apple Silicon IOHIDEventSystem",
        }
    return {"celsius": None, "max_celsius": None, "sensors": 0, "source": "unavailable"}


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
    return {
        "level": level,
        "free_percent": int(free.group(1)) if free else None,
        "source": "kern.memorystatus_vm_pressure_level + memory_pressure",
    }


def state(profile: str = "conservative") -> str:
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
    total_gb = round(vm.total / 2**30, 1)
    avail_gb = round(vm.available / 2**30, 1)
    used_gb = round(total_gb - avail_gb, 1)
    return {
        "total_gb": total_gb,
        "used_gb": used_gb,
        "available_gb": avail_gb,
        "used_percent": round(used_gb / total_gb * 100, 1) if total_gb else 0.0,
        "pressure": pressure(),
        "swap": swap(),
    }


def storage(path: str = "/") -> dict:
    d = shutil.disk_usage(path)
    total_gb = round(d.total / 2**30, 1)
    free_gb = round(d.free / 2**30, 1)
    used_gb = round(total_gb - free_gb, 1)
    return {
        "total_gb": total_gb,
        "used_gb": used_gb,
        "free_gb": free_gb,
        "used_percent": round(used_gb / total_gb * 100, 1) if total_gb else 0.0,
        "warning": free_gb < 70,
        "target_free_gb": "70-100",
    }


def cpu() -> dict:
    return {
        "percent": psutil.cpu_percent(interval=0.1),
        "load_avg": [round(x, 2) for x in psutil.getloadavg()],
        "cores": psutil.cpu_count(),
    }
