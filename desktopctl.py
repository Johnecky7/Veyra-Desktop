#!/usr/bin/env python3
"""Enable Veyra's native XFCE desktop icons and restore prior icon settings.

The desktop itself remains owned by xfdesktop. Veyra deliberately does not put
an invisible/full-screen GTK window over the desktop, so normal clicks, menus,
selection and drag & drop continue to work.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
CONFIG_DIR = HOME / ".config" / "macdock-glass"
BACKUP = CONFIG_DIR / "desktop-icons-backup.json"
GTK_CSS = HOME / ".config" / "gtk-3.0" / "gtk.css"
GTK_CSS_BACKUP = CONFIG_DIR / "gtk-css-backup.json"
GTK_MARKER_START = "/* Veyra Shell selection style: begin */"
GTK_MARKER_END = "/* Veyra Shell selection style: end */"
GTK_SELECTION_CSS = """
/* Veyra Shell selection style: begin */
rubberband, .rubberband {
  background-color: rgba(99, 161, 255, 0.22);
  border: 1px solid rgba(115, 177, 255, 0.92);
  border-radius: 3px;
}
/* Veyra Shell selection style: end */
"""
ICON_SOURCE = Path(__file__).resolve().parent / "assets" / "icons" / "Veyra"
ICON_TARGET = HOME / ".local" / "share" / "icons" / "Veyra"

PROPERTIES = {
    "xfce4-desktop": {
        "/desktop-icons/style": ("int", "2"),
        "/desktop-icons/icon-size": ("uint", "52"),
        "/desktop-icons/sort-folders-before-files": ("bool", "true"),
        "/desktop-icons/file-icons/show-home": ("bool", "true"),
        "/desktop-icons/file-icons/show-filesystem": ("bool", "true"),
        "/desktop-icons/file-icons/show-trash": ("bool", "true"),
        "/desktop-icons/file-icons/show-removable": ("bool", "true"),
        "/desktop-icons/file-icons/show-device-fixed": ("bool", "true"),
        "/desktop-icons/file-icons/show-device-removable": ("bool", "true"),
        "/desktop-icons/file-icons/show-network-removable": ("bool", "true"),
    },
    "xsettings": {
        "/Net/IconThemeName": ("string", "Veyra"),
    },
}


def run(args: list[str], timeout: float = 6.0) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def query(channel: str, prop: str) -> tuple[bool, str]:
    result = run(["xfconf-query", "-c", channel, "-p", prop])
    if result and result.returncode == 0:
        return True, result.stdout.strip()
    return False, ""


def set_property(channel: str, prop: str, kind: str, value: str) -> bool:
    result = run(["xfconf-query", "-c", channel, "-p", prop, "-s", value])
    if result and result.returncode == 0:
        return True
    result = run(["xfconf-query", "-c", channel, "-p", prop, "--create", "-t", kind, "-s", value])
    return bool(result and result.returncode == 0)


def unset_property(channel: str, prop: str) -> bool:
    result = run(["xfconf-query", "-c", channel, "-p", prop, "-r"])
    return bool(result and result.returncode == 0)


def install_icon_theme() -> bool:
    if not ICON_SOURCE.is_dir():
        print("Brak zasobów motywu ikon Veyra; pozostawiam obecny motyw ikon.", file=sys.stderr)
        return False
    ICON_TARGET.parent.mkdir(parents=True, exist_ok=True)
    staging = ICON_TARGET.with_name(".Veyra.installing")
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(ICON_SOURCE, staging)
    if ICON_TARGET.exists():
        shutil.rmtree(ICON_TARGET, ignore_errors=True)
    staging.replace(ICON_TARGET)
    cache = shutil.which("gtk-update-icon-cache")
    if cache:
        run([cache, "-f", "-t", str(ICON_TARGET)], timeout=12)
    return True


def install_selection_style() -> None:
    """Style GTK's native icon-view selection rectangle without overlay windows."""
    GTK_CSS.parent.mkdir(parents=True, exist_ok=True)
    GTK_CSS_BACKUP.parent.mkdir(parents=True, exist_ok=True)
    original_exists = GTK_CSS.exists()
    original = GTK_CSS.read_text(encoding="utf-8", errors="replace") if original_exists else ""
    if not GTK_CSS_BACKUP.exists():
        GTK_CSS_BACKUP.write_text(
            json.dumps({"existed": original_exists, "original": original}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    current = GTK_CSS.read_text(encoding="utf-8", errors="replace") if GTK_CSS.exists() else ""
    start = current.find(GTK_MARKER_START)
    end = current.find(GTK_MARKER_END)
    if start >= 0 and end >= start:
        current = current[:start] + current[end + len(GTK_MARKER_END):]
    current = current.rstrip() + GTK_SELECTION_CSS
    GTK_CSS.write_text(current, encoding="utf-8")


def restore_selection_style() -> None:
    """Remove only Veyra's marked CSS block; preserve unrelated user edits."""
    if not GTK_CSS.exists():
        return
    current = GTK_CSS.read_text(encoding="utf-8", errors="replace")
    start = current.find(GTK_MARKER_START)
    end = current.find(GTK_MARKER_END)
    if start < 0 or end < start:
        return
    updated = (current[:start] + current[end + len(GTK_MARKER_END):]).rstrip() + "\n"
    try:
        backup = json.loads(GTK_CSS_BACKUP.read_text(encoding="utf-8")) if GTK_CSS_BACKUP.exists() else {}
    except (OSError, json.JSONDecodeError):
        backup = {}
    if not updated.strip() and not backup.get("existed", True):
        GTK_CSS.unlink(missing_ok=True)
    else:
        GTK_CSS.write_text(updated, encoding="utf-8")


def enable() -> int:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not shutil.which("xfconf-query"):
        print("Brak xfconf-query. Zainstaluj pakiet xfconf.", file=sys.stderr)
        return 2

    # Take a one-time backup so repeated upgrades never overwrite the original values.
    if not BACKUP.exists():
        snapshot: dict[str, dict[str, dict[str, str | bool]]] = {}
        for channel, props in PROPERTIES.items():
            snapshot[channel] = {}
            for prop, (kind, _value) in props.items():
                exists, old_value = query(channel, prop)
                snapshot[channel][prop] = {"type": kind, "exists": exists, "value": old_value}
        BACKUP.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    install_icon_theme()
    try:
        # Keep the marked GTK CSS block installed. The previous implementation
        # immediately called restore_selection_style() here, cancelling its own
        # change before xfdesktop could load it.
        install_selection_style()
    except OSError as exc:
        print(f"Nie udało się dodać zaokrąglonego zaznaczania pulpitu: {exc}", file=sys.stderr)
    failures: list[str] = []
    for channel, props in PROPERTIES.items():
        for prop, (kind, value) in props.items():
            if not set_property(channel, prop, kind, value):
                failures.append(f"{channel}:{prop}")

    # Refresh the desktop manager without replacing it or touching the wallpaper.
    run(["xfdesktop", "--reload"])
    if failures:
        print("Nie udało się ustawić części opcji pulpitu: " + ", ".join(failures), file=sys.stderr)
        return 1
    print("Włączono natywne ikony pulpitu XFCE: Katalog domowy, System plików, Kosz i podłączone dyski.")
    print("Motyw ikon Veyra jest aktywny; pulpit nadal obsługuje xfdesktop (bez nakładki przechwytującej kliknięcia).")
    return 0


def restore() -> int:
    if not BACKUP.exists():
        restore_selection_style()
        print("Nie znaleziono kopii ustawień ikon pulpitu; przywrócono ewentualne style zaznaczania Veyra.")
        return 0
    try:
        snapshot = json.loads(BACKUP.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Nie można odczytać kopii ustawień pulpitu: {exc}", file=sys.stderr)
        return 1

    failures: list[str] = []
    for channel, props in snapshot.items():
        for prop, item in props.items():
            if item.get("exists"):
                ok = set_property(channel, prop, str(item.get("type", "string")), str(item.get("value", "")))
            else:
                ok = unset_property(channel, prop)
            if not ok:
                failures.append(f"{channel}:{prop}")

    restore_selection_style()
    run(["xfdesktop", "--reload"])
    if failures:
        print("Nie udało się przywrócić części opcji: " + ", ".join(failures), file=sys.stderr)
        return 1
    print("Przywrócono poprzednie ustawienia ikon pulpitu i motywu ikon XFCE.")
    return 0


def status() -> int:
    for channel, props in PROPERTIES.items():
        print(f"[{channel}]")
        for prop in props:
            exists, value = query(channel, prop)
            print(f"{prop} = {value if exists else '(nieustawione)'}")
    return 0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "enable"
    if command == "enable":
        raise SystemExit(enable())
    if command == "restore":
        raise SystemExit(restore())
    if command == "status":
        raise SystemExit(status())
    print("Użycie: desktopctl.py enable|restore|status", file=sys.stderr)
    raise SystemExit(2)
