#!/usr/bin/env python3
"""Build and apply Veyra's Fedora/Adwaita-inspired Xcursor themes."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
ICON_ROOT = HOME / ".local/share/icons"
CONFIG = HOME / ".config/macdock-glass"
BACKUP = CONFIG / "cursor-backup.json"
THEMES = {
    "Veyra-Obsidian": "black",
    "Veyra-Pearl": "white",
}
THEME_REVISION = "2"
CURSOR_SIZE = 64

# Xcursor name -> (SVG artwork, hotspot X, hotspot Y).
# The artwork is deliberately static: there is no pointer trail or tail.
DEFS = {
    # Standard arrow and help cursors.
    "left_ptr": ("arrow", 6, 5), "default": ("arrow", 6, 5),
    "arrow": ("arrow", 6, 5), "top_left_arrow": ("arrow", 6, 5),
    "left_ptr_help": ("help", 6, 5), "question_arrow": ("help", 6, 5),
    "help": ("help", 6, 5),
    # Link, click, drag and drop.
    "pointer": ("hand", 30, 8), "hand": ("hand", 30, 8),
    "hand1": ("hand", 30, 8), "hand2": ("hand", 30, 8),
    "link": ("hand", 30, 8), "context-menu": ("hand", 30, 8),
    "alias": ("hand", 30, 8), "copy": ("hand", 30, 8),
    "grab": ("hand", 30, 8), "grabbing": ("hand", 30, 8),
    "openhand": ("hand", 30, 8), "closedhand": ("hand", 30, 8),
    "dnd-copy": ("hand", 30, 8), "dnd-link": ("hand", 30, 8),
    "dnd-move": ("hand", 30, 8), "dnd-ask": ("hand", 30, 8),
    # Text and busy states.
    "text": ("text", 32, 16), "xterm": ("text", 32, 16),
    "vertical-text": ("text", 32, 16),
    "wait": ("wait", 32, 32), "watch": ("wait", 32, 32),
    "clock": ("wait", 32, 32), "progress": ("progress", 6, 5),
    # Precision, movement and unavailable states.
    "crosshair": ("crosshair", 32, 32), "tcross": ("crosshair", 32, 32),
    "cell": ("crosshair", 32, 32),
    "move": ("move", 32, 32), "fleur": ("move", 32, 32),
    "size-all": ("move", 32, 32), "all-scroll": ("move", 32, 32),
    "not-allowed": ("not-allowed", 32, 32), "no-drop": ("not-allowed", 32, 32),
    "forbidden": ("not-allowed", 32, 32), "dnd-none": ("not-allowed", 32, 32),
    # Horizontal and vertical resizing.
    "ew-resize": ("resize-h", 32, 32), "h_double_arrow": ("resize-h", 32, 32),
    "sb_h_double_arrow": ("resize-h", 32, 32), "col-resize": ("resize-h", 32, 32),
    "left_side": ("resize-h", 32, 32), "right_side": ("resize-h", 32, 32),
    "e-resize": ("resize-h", 32, 32), "w-resize": ("resize-h", 32, 32),
    "ns-resize": ("resize-v", 32, 32), "v_double_arrow": ("resize-v", 32, 32),
    "sb_v_double_arrow": ("resize-v", 32, 32), "row-resize": ("resize-v", 32, 32),
    "top_side": ("resize-v", 32, 32), "bottom_side": ("resize-v", 32, 32),
    "n-resize": ("resize-v", 32, 32), "s-resize": ("resize-v", 32, 32),
    # Diagonal resizing, zoom.
    "nwse-resize": ("resize-diag", 32, 32), "se-resize": ("resize-diag", 32, 32),
    "nw-resize": ("resize-diag", 32, 32), "bd_double_arrow": ("resize-diag", 32, 32),
    "size_bdiag": ("resize-diag", 32, 32),
    "nesw-resize": ("resize-diag", 32, 32), "sw-resize": ("resize-diag", 32, 32),
    "ne-resize": ("resize-diag", 32, 32), "fd_double_arrow": ("resize-diag", 32, 32),
    "size_fdiag": ("resize-diag", 32, 32),
    "zoom-in": ("zoom-in", 22, 22), "zoom-out": ("zoom-out", 22, 22),
}


def call(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            args, cwd=str(cwd) if cwd else None,
            capture_output=True, text=True, timeout=8, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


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
    revision = theme / ".veyra-cursor-revision"
    required = theme / "cursors" / "left_ptr"
    try:
        return required.is_file() and revision.read_text(encoding="utf-8").strip() == THEME_REVISION
    except OSError:
        return False


def install(theme_name: str | None = None) -> bool:
    """Build the selected theme, or both when none is specified, before replacement."""
    if theme_name is not None and theme_name not in THEMES:
        print("Nieznany motyw kursora.", file=sys.stderr)
        return False
    converter = shutil.which("rsvg-convert")
    builder = shutil.which("xcursorgen")
    if not converter or not builder:
        missing = [name for name, path in (("rsvg-convert", converter), ("xcursorgen", builder)) if not path]
        print(
            "Nie można zbudować kursorów Veyra. Brakuje: " + ", ".join(missing) + ". "
            "Zainstaluj narzędzia librsvg i Xcursor, a następnie uruchom ponownie Veyra.",
            file=sys.stderr,
        )
        return False

    ICON_ROOT.mkdir(parents=True, exist_ok=True)
    shapes = sorted({entry[0] for entry in DEFS.values()})
    all_ok = True

    selected_themes = {theme_name: THEMES[theme_name]} if theme_name else THEMES
    for theme_name, color in selected_themes.items():
        staging = ICON_ROOT / f".{theme_name}.build-{os.getpid()}"
        target = ICON_ROOT / theme_name
        previous = ICON_ROOT / f".{theme_name}.previous-{os.getpid()}"
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(previous, ignore_errors=True)
        cursor_dir = staging / "cursors"
        cursor_dir.mkdir(parents=True, exist_ok=True)

        try:
            (staging / "index.theme").write_text(
                "[Icon Theme]\n"
                f"Name={theme_name}\n"
                "Comment=Veyra clean high-contrast Xcursor theme\n"
                "Inherits=Adwaita\n",
                encoding="utf-8",
            )
            for shape in shapes:
                source = ROOT / "assets" / "cursors" / f"{shape}-{color}.svg"
                if not source.is_file():
                    raise RuntimeError(f"Brakuje grafiki {source.name}.")
                png = cursor_dir / f"{shape}.png"
                result = call([converter, "-w", str(CURSOR_SIZE), "-h", str(CURSOR_SIZE), str(source), "-o", str(png)])
                if not result or result.returncode != 0 or not png.is_file():
                    detail = result.stderr.strip() if result else "błąd uruchomienia konwertera"
                    raise RuntimeError(f"Nie udało się przetworzyć {source.name}: {detail}")

            for cursor_name, (shape, hot_x, hot_y) in DEFS.items():
                config = cursor_dir / f".{cursor_name}.conf"
                output = cursor_dir / cursor_name
                config.write_text(f"{CURSOR_SIZE} {hot_x} {hot_y} {shape}.png\n", encoding="utf-8")
                result = call([builder, str(config), str(output)], cwd=cursor_dir)
                config.unlink(missing_ok=True)
                if not result or result.returncode != 0 or not output.is_file():
                    detail = result.stderr.strip() if result else "błąd uruchomienia xcursorgen"
                    raise RuntimeError(f"Nie udało się utworzyć kursora {cursor_name}: {detail}")

            for png in cursor_dir.glob("*.png"):
                png.unlink(missing_ok=True)
            (staging / ".veyra-cursor-revision").write_text(THEME_REVISION + "\n", encoding="utf-8")

            # Keep the working theme until the replacement tree has been built completely.
            if target.exists():
                target.replace(previous)
            try:
                staging.replace(target)
            except Exception:
                if previous.exists() and not target.exists():
                    previous.replace(target)
                raise
            shutil.rmtree(previous, ignore_errors=True)
            print(f"Zbudowano motyw kursora {theme_name}.")
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            if previous.exists() and not target.exists():
                previous.replace(target)
            print(f"Nie udało się zbudować {theme_name}: {exc}", file=sys.stderr)
            all_ok = False

    return all_ok


def apply(theme: str, size: int = 24) -> int:
    CONFIG.mkdir(parents=True, exist_ok=True)
    if not BACKUP.exists():
        old = {
            "name": prop_value("/Gtk/CursorThemeName"),
            "size": prop_value("/Gtk/CursorThemeSize"),
        }
        BACKUP.write_text(json.dumps(old, indent=2), encoding="utf-8")

    if theme == "system":
        return restore()
    if theme not in THEMES:
        print("Nieznany motyw kursora.", file=sys.stderr)
        return 2

    # Updating Veyra replaces bundled SVGs. Rebuild a user's old theme once
    # when its revision marker does not match the shipped artwork.
    if not _theme_is_current(theme):
        if not install(theme) or not _theme_is_current(theme):
            print(f"Motyw {theme} nie jest gotowy; pozostawiam kursor systemowy.", file=sys.stderr)
            return 1

    try:
        requested_size = max(18, min(48, int(size)))
    except (TypeError, ValueError):
        print("Nieprawidłowy rozmiar kursora.", file=sys.stderr)
        return 2

    if not write_prop("/Gtk/CursorThemeName", theme):
        print("Nie udało się ustawić motywu kursora w Xfce.", file=sys.stderr)
        return 1
    if not write_prop("/Gtk/CursorThemeSize", str(requested_size), "int"):
        print("Motyw ustawiono, ale nie udało się zmienić rozmiaru kursora.", file=sys.stderr)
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
