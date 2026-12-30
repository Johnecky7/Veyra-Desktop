#!/usr/bin/env python3
"""Install and apply Veyra's self-contained Fedora/Adwaita-inspired Xcursor themes."""
from __future__ import annotations

import json
import os
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
# Xcursor user theme location documented in Ubuntu's default Xcursor path.
ICON_ROOT = HOME / ".icons"
CONFIG = HOME / ".config/macdock-glass"
BACKUP = CONFIG / "cursor-backup.json"
COMPILED_ROOT = ROOT / "assets" / "cursors" / "compiled"
THEMES = {"Veyra-Obsidian": "black", "Veyra-Pearl": "white"}
THEME_REVISION = "3"
XCURSOR_MAGIC = 0x72756358
XCURSOR_IMAGE_TYPE = 0xFFFD0002
XCURSOR_FILE_VERSION = 0x00010000
XCURSOR_SIZES = (24, 32, 48, 64)

# Xcursor name -> (artwork shape, hotspot X, hotspot Y).
# All artwork is static: no pointer trail, tail, echo or fullscreen overlay.
DEFS = {
    "left_ptr": ("arrow", 6, 5), "default": ("arrow", 6, 5),
    "arrow": ("arrow", 6, 5), "top_left_arrow": ("arrow", 6, 5),
    "left_ptr_help": ("help", 6, 5), "question_arrow": ("help", 6, 5),
    "help": ("help", 6, 5),
    "pointer": ("hand", 30, 8), "hand": ("hand", 30, 8),
    "hand1": ("hand", 30, 8), "hand2": ("hand", 30, 8),
    "link": ("hand", 30, 8), "context-menu": ("hand", 30, 8),
    "alias": ("hand", 30, 8), "copy": ("hand", 30, 8),
    "grab": ("hand", 30, 8), "grabbing": ("hand", 30, 8),
    "openhand": ("hand", 30, 8), "closedhand": ("hand", 30, 8),
    "dnd-copy": ("hand", 30, 8), "dnd-link": ("hand", 30, 8),
    "dnd-move": ("hand", 30, 8), "dnd-ask": ("hand", 30, 8),
    "text": ("text", 32, 16), "xterm": ("text", 32, 16),
    "vertical-text": ("text", 32, 16),
    "wait": ("wait", 32, 32), "watch": ("wait", 32, 32),
    "clock": ("wait", 32, 32), "progress": ("progress", 6, 5),
    "crosshair": ("crosshair", 32, 32), "tcross": ("crosshair", 32, 32),
    "cell": ("crosshair", 32, 32),
    "move": ("move", 32, 32), "fleur": ("move", 32, 32),
    "size-all": ("move", 32, 32), "all-scroll": ("move", 32, 32),
    "not-allowed": ("not-allowed", 32, 32), "no-drop": ("not-allowed", 32, 32),
    "forbidden": ("not-allowed", 32, 32), "dnd-none": ("not-allowed", 32, 32),
    "ew-resize": ("resize-h", 32, 32), "h_double_arrow": ("resize-h", 32, 32),
    "sb_h_double_arrow": ("resize-h", 32, 32), "col-resize": ("resize-h", 32, 32),
    "left_side": ("resize-h", 32, 32), "right_side": ("resize-h", 32, 32),
    "e-resize": ("resize-h", 32, 32), "w-resize": ("resize-h", 32, 32),
    "ns-resize": ("resize-v", 32, 32), "v_double_arrow": ("resize-v", 32, 32),
    "sb_v_double_arrow": ("resize-v", 32, 32), "row-resize": ("resize-v", 32, 32),
    "top_side": ("resize-v", 32, 32), "bottom_side": ("resize-v", 32, 32),
    "n-resize": ("resize-v", 32, 32), "s-resize": ("resize-v", 32, 32),
    "nwse-resize": ("resize-diag", 32, 32), "se-resize": ("resize-diag", 32, 32),
    "nw-resize": ("resize-diag", 32, 32), "bd_double_arrow": ("resize-diag", 32, 32),
    "size_bdiag": ("resize-diag", 32, 32),
    "nesw-resize": ("resize-diag", 32, 32), "sw-resize": ("resize-diag", 32, 32),
    "ne-resize": ("resize-diag", 32, 32), "fd_double_arrow": ("resize-diag", 32, 32),
    "size_fdiag": ("resize-diag", 32, 32),
    "zoom-in": ("zoom-in", 22, 22), "zoom-out": ("zoom-out", 22, 22),
}


def call(args: list[str], timeout: float = 5.0):
    """Run a short Xfce settings command without raising on missing tools."""
    import subprocess
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _valid_xcursor(path: Path) -> bool:
    """Reject truncated or non-Xcursor assets before installing a theme."""
    try:
        data = path.read_bytes()
        if len(data) < 16:
            return False
        magic, header_size, version, count = struct.unpack_from("<4I", data, 0)
        if magic != XCURSOR_MAGIC or version != XCURSOR_FILE_VERSION or count < 1:
            return False
        # The header-size field is 16 bytes; the TOC immediately follows it.
        if header_size != 16 or 16 + count * 12 > len(data):
            return False
        found_sizes = set()
        for index in range(count):
            typ, size, offset = struct.unpack_from("<3I", data, 16 + index * 12)
            if typ != XCURSOR_IMAGE_TYPE or size not in XCURSOR_SIZES:
                return False
            if offset < 16 + count * 12 or offset + 36 > len(data):
                return False
            chunk_header, chunk_type, subtype, chunk_version, width, height, hot_x, hot_y, delay = struct.unpack_from(
                "<9I", data, offset
            )
            if (chunk_header != 36 or chunk_type != typ or subtype != size or chunk_version != 1
                    or width != size or height != size or hot_x >= width or hot_y >= height):
                return False
            if offset + 36 + width * height * 4 > len(data):
                return False
            found_sizes.add(size)
        return found_sizes == set(XCURSOR_SIZES)
    except (OSError, ValueError, struct.error):
        return False


def prop_value(prop: str) -> str | None:
    result = call(["xfconf-query", "-c", "xsettings", "-p", prop])
    return result.stdout.strip() if result and result.returncode == 0 else None


def write_prop(prop: str, value: str, kind: str = "string") -> bool:
    result = call(["xfconf-query", "-c", "xsettings", "-p", prop, "-s", value])
    if result and result.returncode == 0:
        return True
    result = call([
        "xfconf-query", "-c", "xsettings", "-p", prop,
        "--create", "-t", kind, "-s", value,
    ])
    return bool(result and result.returncode == 0)


def _theme_is_current(theme_name: str) -> bool:
    theme = ICON_ROOT / theme_name
    marker = theme / ".veyra-cursor-revision"
    if not (theme / "cursors" / "left_ptr").is_file():
        return False
    try:
        if marker.read_text(encoding="utf-8").strip() != THEME_REVISION:
            return False
        cursor_dir = theme / "cursors"
        return all((cursor_dir / alias).is_file() and _valid_xcursor(cursor_dir / alias) for alias in DEFS)
    except OSError:
        return False


def install(theme_name: str | None = None) -> bool:
    """Install ready-to-use Xcursor binaries; no renderer/compiler is needed."""
    if theme_name is not None and theme_name not in THEMES:
        print("Nieznany motyw kursora.", file=sys.stderr)
        return False
    try:
        ICON_ROOT.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"Nie można utworzyć katalogu motywów Xcursor {ICON_ROOT}: {exc}", file=sys.stderr)
        return False

    selected = {theme_name: THEMES[theme_name]} if theme_name else THEMES
    all_ok = True
    for name, color in selected.items():
        staging = ICON_ROOT / f".{name}.build-{os.getpid()}"
        target = ICON_ROOT / name
        previous = ICON_ROOT / f".{name}.previous-{os.getpid()}"
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(previous, ignore_errors=True)
        cursor_dir = staging / "cursors"
        cursor_dir.mkdir(parents=True, exist_ok=True)
        try:
            (staging / "index.theme").write_text(
                "[Icon Theme]\n"
                f"Name={name}\n"
                "Comment=Veyra static Fedora/Adwaita-inspired Xcursor theme\n"
                "Inherits=Adwaita\n",
                encoding="utf-8",
            )
            for alias, (shape, _hot_x, _hot_y) in DEFS.items():
                source = COMPILED_ROOT / color / shape
                if not _valid_xcursor(source):
                    raise RuntimeError(f"Brakuje lub jest uszkodzony gotowy kursor: {source.relative_to(ROOT)}")
                shutil.copyfile(source, cursor_dir / alias)
            (staging / ".veyra-cursor-revision").write_text(THEME_REVISION + "\n", encoding="utf-8")

            # Replace only after every alias is copied and verified.
            if target.exists():
                target.replace(previous)
            try:
                staging.replace(target)
            except Exception:
                if previous.exists() and not target.exists():
                    previous.replace(target)
                raise
            shutil.rmtree(previous, ignore_errors=True)
            print(f"Zainstalowano motyw {name} w {target} (Xcursor 24/32/48/64 px).")
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            if previous.exists() and not target.exists():
                previous.replace(target)
            print(f"Nie udało się zainstalować {name}: {exc}", file=sys.stderr)
            all_ok = False
    return all_ok


def apply(theme: str, size: int = 24) -> int:
    CONFIG.mkdir(parents=True, exist_ok=True)
    if not BACKUP.exists():
        old = {"name": prop_value("/Gtk/CursorThemeName"), "size": prop_value("/Gtk/CursorThemeSize")}
        BACKUP.write_text(json.dumps(old, indent=2), encoding="utf-8")
    if theme == "system":
        return restore()
    if theme not in THEMES:
        print("Nieznany motyw kursora.", file=sys.stderr)
        return 2
    if not _theme_is_current(theme):
        if not install(theme) or not _theme_is_current(theme):
            print(f"Motyw {theme} nie jest gotowy; nie zmieniono aktywnego kursora.", file=sys.stderr)
            return 1
    try:
        requested_size = max(18, min(48, int(size)))
    except (TypeError, ValueError):
        print("Nieprawidłowy rozmiar kursora.", file=sys.stderr)
        return 2
    if not write_prop("/Gtk/CursorThemeName", theme):
        print("Nie udało się ustawić /Gtk/CursorThemeName przez xfconf-query.", file=sys.stderr)
        return 1
    if not write_prop("/Gtk/CursorThemeSize", str(requested_size), "int"):
        print("Motyw ustawiono, ale nie udało się ustawić rozmiaru kursora.", file=sys.stderr)
        return 1
    print(f"Aktywowano {theme} ({requested_size}px), bez śladu kursora.")
    return 0


def restore() -> int:
    if not BACKUP.exists():
        print("Brak kopii poprzedniego motywu kursora; nie zmieniono ustawień.")
        return 0
    try:
        old = json.loads(BACKUP.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        old = {}
    if old.get("name") is not None:
        write_prop("/Gtk/CursorThemeName", str(old["name"]))
    if old.get("size") is not None:
        write_prop("/Gtk/CursorThemeSize", str(old["size"]), "int")
    print("Przywrócono poprzedni motyw kursora.")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "install":
        raise SystemExit(0 if install() else 1)
    if args[0] == "apply":
        selected = args[1] if len(args) > 1 else "system"
        size = args[2] if len(args) > 2 else 24
        raise SystemExit(apply(selected, size))
    if args[0] == "restore":
        raise SystemExit(restore())
    raise SystemExit("Użycie: cursorctl.py install|apply [system|Veyra-Obsidian|Veyra-Pearl] [rozmiar]|restore")
