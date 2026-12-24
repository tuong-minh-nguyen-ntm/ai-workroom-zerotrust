"""Real-time 30 FPS macOS Screen Mirroring (ScreenCaptureKit) & CoreGraphics Mouse/Trackpad Controller.
Strictly authorized ONLY for iPhone 16 Pro Max (n2dVtrEv6s11CNTRL) and MacBook Pro M4 Pro."""
import asyncio
import ctypes
import os
import struct
import tempfile
import time
from pathlib import Path
from typing import AsyncIterator

from . import macos_controller

import sys


class _MacOnlyLib:
    """Placeholder for macOS frameworks on Windows/Linux so the module can import; any real call raises."""

    def __init__(self, name: str) -> None:
        object.__setattr__(self, "_name", name)

    def __getattr__(self, item: str):
        return _MacOnlyLib(f"{self._name}.{item}")

    def __call__(self, *args, **kwargs):
        raise RuntimeError(f"{self._name}: screen mirroring and mouse control are supported on macOS only.")


def _load_framework(path: str, label: str):
    if sys.platform != "darwin":
        return _MacOnlyLib(label)
    return ctypes.CDLL(path)


_cg = _load_framework("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", "CoreGraphics")
_as = _load_framework("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices", "ApplicationServices")
_cf = _load_framework("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", "CoreFoundation")

STREAM_BIN = Path(__file__).resolve().parents[2] / "bin" / "macos_stream"


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


_cg.CGMainDisplayID.restype = ctypes.c_uint32
_cg.CGDisplayPixelsWide.argtypes = [ctypes.c_uint32]
_cg.CGDisplayPixelsWide.restype = ctypes.c_size_t
_cg.CGDisplayPixelsHigh.argtypes = [ctypes.c_uint32]
_cg.CGDisplayPixelsHigh.restype = ctypes.c_size_t

_cg.CGEventCreate.argtypes = [ctypes.c_void_p]
_cg.CGEventCreate.restype = ctypes.c_void_p
_cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
_cg.CGEventGetLocation.restype = CGPoint

_cg.CGEventCreateMouseEvent.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint32,
    CGPoint,
    ctypes.c_uint32,
]
_cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p

_cg.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
_cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
_cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]

_cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
_cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p

_cg.CGEventKeyboardSetUnicodeString.argtypes = [
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_uint16),
]

_cg.CGEventCreateScrollWheelEvent.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_uint32,
    ctypes.c_int32,
    ctypes.c_int32,
]
_cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p

_cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
_cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
_cf.CFStringCreateWithCString.restype = ctypes.c_void_p
_cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_cf.CFDictionaryGetValue.restype = ctypes.c_void_p
_cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
_cf.CFBooleanGetValue.restype = ctypes.c_bool
_cf.CFRelease.argtypes = [ctypes.c_void_p]
_as.AXIsProcessTrusted.restype = ctypes.c_bool

kCGHIDEventTap = 0
kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGEventMouseMoved = 5
kCGEventLeftMouseDragged = 6
kCGMouseButtonLeft = 0
kCGMouseButtonRight = 1
kCGMouseEventClickState = 1
kCGScrollEventUnitPixel = 0
kCGEventFlagMaskShift = 0x20000
kCGEventFlagMaskControl = 0x40000
kCGEventFlagMaskCommand = 0x100000

# macOS US ANSI virtual keycodes: char -> (keycode, needs_shift)
_ANSI_KEY_MAP: dict[str, tuple[int, bool]] = {
    "a": (0, False), "s": (1, False), "d": (2, False), "f": (3, False), "h": (4, False),
    "g": (5, False), "z": (6, False), "x": (7, False), "c": (8, False), "v": (9, False),
    "b": (11, False), "q": (12, False), "w": (13, False), "e": (14, False), "r": (15, False),
    "y": (16, False), "t": (17, False), "1": (18, False), "2": (19, False), "3": (20, False),
    "4": (21, False), "6": (22, False), "5": (23, False), "=": (24, False), "9": (25, False),
    "7": (26, False), "-": (27, False), "8": (28, False), "0": (29, False), "]": (30, False),
    "o": (31, False), "u": (32, False), "[": (33, False), "i": (34, False), "p": (35, False),
    "l": (37, False), "j": (38, False), "'": (39, False), "k": (40, False), ";": (41, False),
    "\\": (42, False), ",": (43, False), "/": (44, False), "n": (45, False), "m": (46, False),
    ".": (47, False), " ": (49, False), "`": (50, False),
    "!": (18, True), "@": (19, True), "#": (20, True), "$": (21, True), "%": (23, True),
    "^": (22, True), "&": (26, True), "*": (28, True), "(": (25, True), ")": (29, True),
    "_": (27, True), "+": (24, True), "{": (33, True), "}": (30, True), "|": (42, True),
    ":": (41, True), '"': (39, True), "<": (43, True), ">": (47, True), "?": (44, True),
    "~": (50, True),
}
for _ch, (_kc, _) in list(_ANSI_KEY_MAP.items()):
    if "a" <= _ch <= "z":
        _ANSI_KEY_MAP[_ch.upper()] = (_kc, True)

_SHORTCUT_KEYS = {
    "cmd_s": (1, kCGEventFlagMaskCommand),   # Save
    "cmd_w": (13, kCGEventFlagMaskCommand),  # Close window/tab
    "cmd_q": (12, kCGEventFlagMaskCommand),  # Quit app
    "lock_screen": (12, kCGEventFlagMaskControl | kCGEventFlagMaskCommand),  # Ctrl+Cmd+Q
}

_capture_lock = asyncio.Lock()


def send_shortcut(name: str) -> bool:
    """Sends a macOS keyboard shortcut (e.g. cmd_s, cmd_w) via CoreGraphics."""
    pair = _SHORTCUT_KEYS.get(name.lower())
    if not pair:
        return False
    keycode, flags = pair
    down = _cg.CGEventCreateKeyboardEvent(None, keycode, True)
    up = _cg.CGEventCreateKeyboardEvent(None, keycode, False)
    if down:
        _cg.CGEventSetFlags(down, flags)
        _cg.CGEventPost(kCGHIDEventTap, down)
        _cf.CFRelease(down)
    time.sleep(0.015)
    if up:
        _cg.CGEventSetFlags(up, flags)
        _cg.CGEventPost(kCGHIDEventTap, up)
        _cf.CFRelease(up)
    return True


def is_screen_locked() -> bool:
    """Returns True if macOS session is currently at the Lock Screen (loginwindow)."""
    d = _cg.CGSessionCopyCurrentDictionary()
    if not d:
        return False
    k = _cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)
    try:
        v = _cf.CFDictionaryGetValue(d, k) if k else None
        return bool(_cf.CFBooleanGetValue(v)) if v else False
    finally:
        if k:
            _cf.CFRelease(k)
        _cf.CFRelease(d)


def _tap_keycode(keycode: int, flags: int = 0) -> None:
    d = _cg.CGEventCreateKeyboardEvent(None, keycode, True)
    u = _cg.CGEventCreateKeyboardEvent(None, keycode, False)
    if d:
        _cg.CGEventSetFlags(d, flags)
        _cg.CGEventPost(kCGHIDEventTap, d)
        _cf.CFRelease(d)
    time.sleep(0.012)
    if u:
        _cg.CGEventSetFlags(u, 0)
        _cg.CGEventPost(kCGHIDEventTap, u)
        _cf.CFRelease(u)
    time.sleep(0.012)


def wake_and_unlock_screen(secret: str) -> str:
    """Wakes display without pressing Escape (which turns Lock Screen black!) and enters
    the Keychain password using hardware ANSI virtual keycodes only when the screen is locked."""
    w, h = get_display_size()
    # Gentle mouse nudge + Shift modifier tap wakes Lock Screen & focuses password field (never sleeps display!)
    _post_mouse(kCGEventMouseMoved, w * 0.5, h * 0.5)
    time.sleep(0.03)
    _post_mouse(kCGEventMouseMoved, w * 0.5 + 2.0, h * 0.5)
    _tap_keycode(56, 0)  # Left Shift tap: wakes display, never triggers Lock Screen sleep

    if not is_screen_locked():
        return "already_unlocked"

    time.sleep(0.55)
    # Clear any partial characters in the Lock Screen password field (Cmd+A then Delete)
    _tap_keycode(0, kCGEventFlagMaskCommand)
    _tap_keycode(51, 0)
    time.sleep(0.05)

    for ch in secret:
        mapped = _ANSI_KEY_MAP.get(ch)
        if mapped is not None:
            kc, shift = mapped
            _tap_keycode(kc, kCGEventFlagMaskShift if shift else 0)
        else:
            utf16_units = ch.encode("utf-16-le")
            count = len(utf16_units) // 2
            arr = (ctypes.c_uint16 * count).from_buffer_copy(utf16_units)
            kd = _cg.CGEventCreateKeyboardEvent(None, 0, True)
            ku = _cg.CGEventCreateKeyboardEvent(None, 0, False)
            if kd:
                _cg.CGEventKeyboardSetUnicodeString(kd, count, arr)
                _cg.CGEventPost(kCGHIDEventTap, kd)
                _cf.CFRelease(kd)
            time.sleep(0.012)
            if ku:
                _cg.CGEventKeyboardSetUnicodeString(ku, count, arr)
                _cg.CGEventPost(kCGHIDEventTap, ku)
                _cf.CFRelease(ku)
            time.sleep(0.012)

    time.sleep(0.05)
    _tap_keycode(36, 0)  # Return
    return "unlocked"


def get_display_size() -> tuple[int, int]:
    mid = _cg.CGMainDisplayID()
    w = int(_cg.CGDisplayPixelsWide(mid)) or 1728
    h = int(_cg.CGDisplayPixelsHigh(mid)) or 1117
    return w, h


def get_cursor_pos() -> tuple[float, float]:
    ev = _cg.CGEventCreate(None)
    if not ev:
        w, h = get_display_size()
        return w * 0.5, h * 0.5
    pt = _cg.CGEventGetLocation(ev)
    _cf.CFRelease(ev)
    return float(pt.x), float(pt.y)


def is_accessibility_trusted() -> bool:
    try:
        return bool(_as.AXIsProcessTrusted())
    except Exception:  # noqa: BLE001
        return False


async def stream_mjpeg_30fps(max_width: int = 1080, fps: int = 30, quality: float = 0.52) -> AsyncIterator[bytes]:
    """Streams real-time 30 FPS multipart MJPEG frames directly from Apple ScreenCaptureKit,
    with automatic fallback to screencapture MJPEG if SCStream exits (e.g. after reboot/TCC)."""
    max_width = max(480, min(1920, int(max_width)))
    fps = max(10, min(60, int(fps)))
    quality = max(0.25, min(0.85, float(quality)))

    q_int = max(25, min(85, int(quality * 100)))
    if not is_screen_locked():
        try:
            proc_wake = await asyncio.create_subprocess_exec(
                "/usr/bin/caffeinate", "-u", "-t", "2",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            asyncio.create_task(proc_wake.wait())
        except Exception:  # noqa: BLE001
            pass
    try:
        while True:
            sc_frames = 0
            if STREAM_BIN.exists() and not is_screen_locked():
                proc = await asyncio.create_subprocess_exec(
                    str(STREAM_BIN),
                    str(max_width),
                    str(fps),
                    f"{quality:.2f}",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=macos_controller.ENRICHED_ENV,
                )
                assert proc.stdout is not None
                try:
                    while True:
                        hdr = await asyncio.wait_for(proc.stdout.readexactly(4), timeout=2.0)
                        length = struct.unpack(">I", hdr)[0]
                        if length <= 0 or length > 10_000_000:
                            continue
                        jpeg_bytes = await asyncio.wait_for(proc.stdout.readexactly(length), timeout=2.0)
                        sc_frames += 1
                        yield (
                            b"--frame\r\n"
                            b"Content-Type: image/jpeg\r\n"
                            + f"Content-Length: {len(jpeg_bytes)}\r\n\r\n".encode("ascii")
                            + jpeg_bytes
                            + b"\r\n"
                        )
                except (asyncio.IncompleteReadError, asyncio.TimeoutError):
                    pass
                finally:
                    if proc.returncode is None:
                        proc.terminate()
                        try:
                            await asyncio.wait_for(proc.wait(), timeout=1.0)
                        except asyncio.TimeoutError:
                            proc.kill()

            # If SCStream exited (e.g. during Lock Screen / display sleep), stream fallback frames and retry SCStream once unlocked!
            for _ in range(15 if sc_frames == 0 else 5):
                try:
                    jpeg_bytes, _, _, _ = await capture_screen_jpeg(max_width=max_width, quality=q_int)
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(jpeg_bytes)}\r\n\r\n".encode("ascii")
                        + jpeg_bytes
                        + b"\r\n"
                    )
                except Exception:  # noqa: BLE001
                    await asyncio.sleep(0.35)
                if STREAM_BIN.exists() and not is_screen_locked():
                    break
                await asyncio.sleep(0.25)
    except (asyncio.CancelledError, GeneratorExit):
        pass


async def capture_screen_jpeg(max_width: int = 1120, quality: int = 52) -> tuple[bytes, int, int, bool]:
    """Single-frame capture: tries ScreenCaptureKit (`macos_stream`) first, then falls back to `screencapture`."""
    max_width = max(480, min(1920, int(max_width)))
    quality = max(25, min(85, int(quality)))
    w, h = get_display_size()
    trusted = is_accessibility_trusted()

    if STREAM_BIN.exists() and not is_screen_locked():
        p_sc = await asyncio.create_subprocess_exec(
            str(STREAM_BIN),
            str(max_width),
            "15",
            f"{quality / 100.0:.2f}",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=macos_controller.ENRICHED_ENV,
        )
        try:
            assert p_sc.stdout is not None
            hdr = await asyncio.wait_for(p_sc.stdout.readexactly(4), timeout=1.5)
            ln = struct.unpack(">I", hdr)[0]
            if 0 < ln <= 10_000_000:
                jpg = await asyncio.wait_for(p_sc.stdout.readexactly(ln), timeout=1.5)
                if jpg:
                    return jpg, w, h, trusted
        except Exception:  # noqa: BLE001
            pass
        finally:
            if p_sc.returncode is None:
                p_sc.terminate()
                try:
                    await asyncio.wait_for(p_sc.wait(), timeout=0.5)
                except asyncio.TimeoutError:
                    p_sc.kill()

    async with _capture_lock:
        fd, tmp_path = tempfile.mkstemp(prefix="workroom_screen_", suffix=".jpg")
        os.close(fd)
        try:
            p = await asyncio.create_subprocess_exec(
                "/usr/sbin/screencapture",
                "-x",
                "-C",
                "-t",
                "jpg",
                tmp_path,
                env=macos_controller.ENRICHED_ENV,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, errb = await asyncio.wait_for(p.communicate(), timeout=4.0)
            if p.returncode != 0 or not Path(tmp_path).exists() or Path(tmp_path).stat().st_size == 0:
                msg = errb.decode("utf-8", errors="replace").strip() or "Screen capture unavailable."
                raise RuntimeError(msg)

            p2 = await asyncio.create_subprocess_exec(
                "/usr/bin/sips",
                "-Z",
                str(max_width),
                "-s",
                "formatOptions",
                str(quality),
                tmp_path,
                env=macos_controller.ENRICHED_ENV,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(p2.communicate(), timeout=3.0)
            data = Path(tmp_path).read_bytes()
            return data, w, h, trusted
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass


def _post_mouse(event_type: int, x: float, y: float, button: int = kCGMouseButtonLeft, click_state: int = 1):
    ev = _cg.CGEventCreateMouseEvent(None, event_type, CGPoint(x, y), button)
    if not ev:
        return
    if click_state > 1:
        _cg.CGEventSetIntegerValueField(ev, kCGMouseEventClickState, click_state)
    _cg.CGEventPost(kCGHIDEventTap, ev)
    _cf.CFRelease(ev)


def _post_scroll(x: float, y: float, dx: int, dy: int):
    _post_mouse(kCGEventMouseMoved, x, y)
    ev = _cg.CGEventCreateScrollWheelEvent(None, kCGScrollEventUnitPixel, 2, int(dy), int(dx))
    if ev:
        _cg.CGEventPost(kCGHIDEventTap, ev)
        _cf.CFRelease(ev)


async def inject_input(payload: dict) -> dict:
    """Injects real mouse / trackpad interactions into macOS."""
    w, h = get_display_size()
    itype = str(payload.get("type", "click")).lower()
    nx = max(0.0, min(1.0, float(payload.get("nx", 0.5))))
    ny = max(0.0, min(1.0, float(payload.get("ny", 0.5))))
    x = nx * w
    y = ny * h

    if itype == "open_accessibility":
        await asyncio.create_subprocess_exec(
            "/usr/bin/open",
            "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
            env=macos_controller.ENRICHED_ENV,
        )
        return {"ok": True, "action": "open_accessibility", "accessibility_trusted": is_accessibility_trusted()}

    if itype == "move_delta":
        cx, cy = get_cursor_pos()
        dx = float(payload.get("dx", 0))
        dy = float(payload.get("dy", 0))
        x = max(0.0, min(float(w - 1), cx + dx))
        y = max(0.0, min(float(h - 1), cy + dy))
        _post_mouse(kCGEventMouseMoved, x, y)
    elif itype == "click_here":
        x, y = get_cursor_pos()
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 1)
        await asyncio.sleep(0.012)
        _post_mouse(kCGEventLeftMouseUp, x, y, kCGMouseButtonLeft, 1)
    elif itype == "double_click_here":
        x, y = get_cursor_pos()
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 1)
        _post_mouse(kCGEventLeftMouseUp, x, y, kCGMouseButtonLeft, 1)
        await asyncio.sleep(0.025)
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 2)
        _post_mouse(kCGEventLeftMouseUp, x, y, kCGMouseButtonLeft, 2)
    elif itype == "right_click_here":
        x, y = get_cursor_pos()
        _post_mouse(kCGEventRightMouseDown, x, y, kCGMouseButtonRight, 1)
        await asyncio.sleep(0.012)
        _post_mouse(kCGEventRightMouseUp, x, y, kCGMouseButtonRight, 1)
    elif itype == "scroll_here":
        x, y = get_cursor_pos()
        _post_scroll(x, y, int(payload.get("dx", 0)), int(payload.get("dy", 0)))
    elif itype == "move":
        _post_mouse(kCGEventMouseMoved, x, y)
    elif itype == "click":
        _post_mouse(kCGEventMouseMoved, x, y)
        await asyncio.sleep(0.008)
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 1)
        await asyncio.sleep(0.012)
        _post_mouse(kCGEventLeftMouseUp, x, y, kCGMouseButtonLeft, 1)
    elif itype == "double_click":
        _post_mouse(kCGEventMouseMoved, x, y)
        await asyncio.sleep(0.008)
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 1)
        _post_mouse(kCGEventLeftMouseUp, x, y, kCGMouseButtonLeft, 1)
        await asyncio.sleep(0.025)
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 2)
        _post_mouse(kCGEventLeftMouseUp, x, y, kCGMouseButtonLeft, 2)
    elif itype == "right_click":
        _post_mouse(kCGEventMouseMoved, x, y)
        await asyncio.sleep(0.008)
        _post_mouse(kCGEventRightMouseDown, x, y, kCGMouseButtonRight, 1)
        await asyncio.sleep(0.012)
        _post_mouse(kCGEventRightMouseUp, x, y, kCGMouseButtonRight, 1)
    elif itype == "drag":
        end_nx = max(0.0, min(1.0, float(payload.get("end_nx", nx))))
        end_ny = max(0.0, min(1.0, float(payload.get("end_ny", ny))))
        ex, ey = end_nx * w, end_ny * h
        _post_mouse(kCGEventMouseMoved, x, y)
        await asyncio.sleep(0.008)
        _post_mouse(kCGEventLeftMouseDown, x, y, kCGMouseButtonLeft, 1)
        for s in range(1, 9):
            frac = s / 8.0
            _post_mouse(kCGEventLeftMouseDragged, x + (ex - x) * frac, y + (ey - y) * frac, kCGMouseButtonLeft, 1)
            await asyncio.sleep(0.01)
        _post_mouse(kCGEventLeftMouseUp, ex, ey, kCGMouseButtonLeft, 1)
    elif itype == "scroll":
        _post_scroll(x, y, int(payload.get("dx", 0)), int(payload.get("dy", 0)))
    else:
        raise ValueError(f"Unsupported input type: {itype}")

    return {
        "ok": True,
        "type": itype,
        "x": round(x, 1),
        "y": round(y, 1),
        "screen_w": w,
        "screen_h": h,
        "accessibility_trusted": is_accessibility_trusted(),
    }
