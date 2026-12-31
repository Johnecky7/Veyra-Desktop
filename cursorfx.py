#!/usr/bin/env python3
"""Small X11 shake-to-locate helper; enlarges the real Xcursor, no overlay."""
from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import os
import signal
import subprocess
import sys
import time
from collections import deque
from typing import Iterable

RUNNING = True
POLL_SECONDS = 0.025
MOTION_POLL_SECONDS = 0.012
ACTIVE_MOTION_SECONDS = 0.46
WINDOW_SECONDS = 0.64
MAGNIFY_SECONDS = 0.95


def detect_shake(samples: Iterable[tuple[float, int, int]], base_size: int = 24) -> bool:
    """Detect deliberate horizontal or vertical shake without reacting to straight motion."""
    points = list(samples)
    if len(points) < 5:
        return False
    elapsed = points[-1][0] - points[0][0]
    if elapsed < 0 or elapsed > WINDOW_SECONDS:
        return False

    deltas = [
        (points[index][1] - points[index - 1][1], points[index][2] - points[index - 1][2])
        for index in range(1, len(points))
    ]
    total_x = sum(abs(dx) for dx, _dy in deltas)
    total_y = sum(abs(dy) for _dx, dy in deltas)
    axis = 0 if total_x >= total_y else 1
    movements = [delta[axis] for delta in deltas]
    path = sum(abs(value) for value in movements)
    dead_zone = max(4, int(base_size * 0.15))
    signs = [1 if value > 0 else -1 for value in movements if abs(value) >= dead_zone]
    reversals = sum(left != right for left, right in zip(signs, signs[1:]))
    coordinates = [point[1 + axis] for point in points]
    extent = max(coordinates) - min(coordinates)

    # A couple of clear direction changes are required, but the path/extent
    # thresholds are intentionally lower than the original 0.12.11 values.
    return (
        path >= max(96, int(base_size * 4.0))
        and reversals >= 2
        and extent >= max(30, int(base_size * 1.2))
    )


def _set_cursor_size(size: int) -> bool:
    """Set Xfce's XSettings cursor size; fall back to creating the property."""
    command = ["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeSize", "-s", str(size)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=2, check=False)
        if result.returncode == 0:
            return True
        result = subprocess.run(
            ["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeSize",
             "--create", "-t", "int", "-s", str(size)],
            capture_output=True, text=True, timeout=2, check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class X11Pointer:
    """Minimal Xlib pointer query; no python-xlib or polling executable needed."""

    def __init__(self) -> None:
        library = ctypes.util.find_library("X11")
        if not library:
            raise RuntimeError("Nie znaleziono biblioteki libX11.")
        self.x11 = ctypes.CDLL(library)
        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XDefaultScreen.argtypes = [ctypes.c_void_p]
        self.x11.XDefaultScreen.restype = ctypes.c_int
        self.x11.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x11.XRootWindow.restype = ctypes.c_ulong
        self.x11.XQueryPointer.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_uint),
        ]
        self.x11.XQueryPointer.restype = ctypes.c_int
        self.x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.display = self.x11.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError("Nie można połączyć się z serwerem X11 (DISPLAY).")
        self.root = self.x11.XRootWindow(self.display, self.x11.XDefaultScreen(self.display))

    def position(self) -> tuple[int, int] | None:
        root_return = ctypes.c_ulong()
        child_return = ctypes.c_ulong()
        root_x = ctypes.c_int()
        root_y = ctypes.c_int()
        win_x = ctypes.c_int()
        win_y = ctypes.c_int()
        mask = ctypes.c_uint()
        ok = self.x11.XQueryPointer(
            self.display, self.root,
            ctypes.byref(root_return), ctypes.byref(child_return),
            ctypes.byref(root_x), ctypes.byref(root_y),
            ctypes.byref(win_x), ctypes.byref(win_y), ctypes.byref(mask),
        )
        return (root_x.value, root_y.value) if ok else None

    def close(self) -> None:
        if self.display:
            self.x11.XCloseDisplay(self.display)
            self.display = None


def _stop(_signum: int, _frame) -> None:
    global RUNNING
    RUNNING = False


def run_shake_monitor(base_size: int, magnified_size: int) -> int:
    """Watch for a quick shake and briefly magnify the real system pointer."""
    base_size = max(18, min(48, int(base_size)))
    magnified_size = max(base_size + 8, min(64, int(magnified_size)))
    try:
        pointer = X11Pointer()
    except (OSError, RuntimeError) as exc:
        print(f"Veyra cursor FX: {exc}", file=sys.stderr)
        return 1

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    parent_pid = os.getppid()
    samples: deque[tuple[float, int, int]] = deque(maxlen=48)
    previous: tuple[int, int] | None = None
    active_until = 0.0
    last_trigger = 0.0
    motion_until = 0.0
    magnified = False
    if not _set_cursor_size(base_size):
        pointer.close()
        print("Nie udało się ustawić bazowego rozmiaru kursora przez xfconf-query.", file=sys.stderr)
        return 1
    print(
        f"Veyra shake-to-locate aktywny: {base_size}px -> {magnified_size}px; adaptive pointer polling.",
        flush=True,
    )
    try:
        while RUNNING and os.getppid() == parent_pid:
            started = time.monotonic()
            position = pointer.position()
            if position is not None and previous != position:
                samples.append((started, position[0], position[1]))
                previous = position
                motion_until = started + ACTIVE_MOTION_SECONDS

            while samples and started - samples[0][0] > WINDOW_SECONDS:
                samples.popleft()

            if started - last_trigger >= 0.55 and detect_shake(samples, base_size):
                last_trigger = started
                active_until = started + MAGNIFY_SECONDS
                if not magnified:
                    magnified = _set_cursor_size(magnified_size)
                    if magnified:
                        print("Wykryto potrząśnięcie — powiększono kursor.", flush=True)
                    else:
                        print("Nie udało się powiększyć kursora przez xfconf-query.", file=sys.stderr, flush=True)

            if magnified and started >= active_until:
                _set_cursor_size(base_size)
                magnified = False

            # Poll gently while idle and faster only while the pointer is moving.
            interval = MOTION_POLL_SECONDS if started < motion_until else POLL_SECONDS
            time.sleep(max(0.002, interval - (time.monotonic() - started)))
    finally:
        if magnified:
            _set_cursor_size(base_size)
        pointer.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Veyra X11 shake-to-locate pointer helper")
    sub = parser.add_subparsers(dest="command", required=True)
    shake = sub.add_parser("shake", help="temporarily enlarge the pointer after a quick shake")
    shake.add_argument("--base-size", type=int, default=24)
    shake.add_argument("--magnified-size", type=int, default=48)
    args = parser.parse_args()
    if args.command == "shake":
        return run_shake_monitor(args.base_size, args.magnified_size)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
