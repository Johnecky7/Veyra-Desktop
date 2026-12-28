#!/usr/bin/env python3
"""Install and switch Veyra's local Xcursor themes without changing system files."""
from __future__ import annotations
import json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
ICON_ROOT = HOME / ".local/share/icons"
CONFIG = HOME / ".config/macdock-glass"
BACKUP = CONFIG / "cursor-backup.json"
DEFS = {
    "left_ptr": ("arrow", 5, 5), "default": ("arrow", 5, 5), "arrow": ("arrow", 5, 5),
    "pointer": ("hand", 23, 8), "hand2": ("hand", 23, 8), "hand": ("hand", 23, 8),
    "link": ("hand", 23, 8), "grab": ("hand", 23, 8), "grabbing": ("hand", 23, 8),
    "text": ("text", 32, 32), "xterm": ("text", 32, 32),
    "wait": ("paw", 31, 31), "watch": ("paw", 31, 31), "progress": ("paw", 31, 31),
    "help": ("paw", 31, 31), "crosshair": ("crosshair", 32, 32),
    "move": ("move", 32, 32), "fleur": ("move", 32, 32), "size-all": ("move", 32, 32),
    "not-allowed": ("not-allowed", 32, 32), "no-drop": ("not-allowed", 32, 32),
    "copy": ("hand", 23, 8),
}


def call(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=8, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def prop_value(prop: str) -> str | None:
    r = call(["xfconf-query", "-c", "xsettings", "-p", prop])
    return r.stdout.strip() if r and r.returncode == 0 else None


def write_prop(prop: str, value: str, kind: str = "string") -> bool:
    r = call(["xfconf-query", "-c", "xsettings", "-p", prop, "-s", value])
    if r and r.returncode == 0:
        return True
    r = call(["xfconf-query", "-c", "xsettings", "-p", prop, "--create", "-t", kind, "-s", value])
    return bool(r and r.returncode == 0)


def install() -> None:
    """Build the optional cursor themes; a cursor build failure never aborts Veyra."""
    converter = shutil.which("rsvg-convert")
    builder = shutil.which("xcursorgen")
    if not converter or not builder:
        print("Pominięto opcjonalne kursory Veyra: wymagane są librsvg2-bin i x11-apps.")
        return
    ICON_ROOT.mkdir(parents=True, exist_ok=True)
    for theme_name, color in (("Veyra-Obsidian", "black"), ("Veyra-Pearl", "white")):
        staging = ICON_ROOT / f".{theme_name}.build"
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        cursor_dir = staging / "cursors"
        cursor_dir.mkdir(parents=True, exist_ok=True)
        try:
            (staging / "index.theme").write_text(
                f"[Icon Theme]\nName={theme_name}\nComment=Veyra minimal cursor theme\nInherits=Adwaita\n", encoding="utf-8"
            )
            shapes = {value[0] for value in DEFS.values()}
            for shape in shapes:
                source = ROOT / "assets/cursors" / f"{shape}-{color}.svg"
                png = cursor_dir / f"{shape}.png"
                result = call([converter, "-w", "64", "-h", "64", str(source), "-o", str(png)])
                if not result or result.returncode != 0 or not png.exists():
                    detail = result.stderr.strip() if result else "converter timeout/error"
                    raise RuntimeError(f"Nie udało się przetworzyć {source.name}: {detail}")
            for cursor_name, (shape, hotx, hoty) in DEFS.items():
                conf = cursor_dir / f".{cursor_name}.conf"
                conf.write_text(f"64 {hotx} {hoty} {shape}.png\n", encoding="utf-8")
                # xcursorgen resolves the image filename relative to its working directory.
                result = call([builder, str(conf), str(cursor_dir / cursor_name)], cwd=cursor_dir)
                conf.unlink(missing_ok=True)
                if not result or result.returncode != 0 or not (cursor_dir / cursor_name).exists():
                    detail = result.stderr.strip() if result else "xcursorgen timeout/error"
                    raise RuntimeError(f"Nie udało się utworzyć kursora {cursor_name}: {detail}")
            for png in cursor_dir.glob("*.png"):
                png.unlink(missing_ok=True)
            target = ICON_ROOT / theme_name
            if target.exists():
                shutil.rmtree(target)
            staging.replace(target)
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            print(f"Nie udało się zbudować {theme_name}; pomijam motyw kursora: {exc}", file=sys.stderr)
    print("Zakończono instalację opcjonalnych kursorów Veyra.")


def apply(theme: str, size: int = 24) -> int:
    CONFIG.mkdir(parents=True, exist_ok=True)
    if not BACKUP.exists():
        old = {"name": prop_value("/Gtk/CursorThemeName"), "size": prop_value("/Gtk/CursorThemeSize")}
        BACKUP.write_text(json.dumps(old, indent=2), encoding="utf-8")
    if theme == "system":
        return restore()
    if theme not in ("Veyra-Obsidian", "Veyra-Pearl"):
        print("Nieznany motyw kursora.", file=sys.stderr); return 2
    if not (ICON_ROOT / theme / "cursors" / "left_ptr").is_file():
        print(f"Motyw {theme} nie jest kompletny; pozostawiam kursor systemowy.", file=sys.stderr)
        return 1
    if not write_prop("/Gtk/CursorThemeName", theme):
        print("Nie udało się ustawić motywu kursora w Xfce.", file=sys.stderr); return 1
    write_prop("/Gtk/CursorThemeSize", str(max(18, min(48, int(size)))), "int")
    print(f"Aktywowano {theme} ({size}px). Wylogowanie może być wymagane w części aplikacji.")
    return 0


def restore() -> int:
    if not BACKUP.exists():
        return 0
    try: old = json.loads(BACKUP.read_text(encoding="utf-8"))
    except Exception: old = {}
    if old.get("name") is not None: write_prop("/Gtk/CursorThemeName", str(old["name"]))
    if old.get("size") is not None: write_prop("/Gtk/CursorThemeSize", str(old["size"]), "int")
    print("Przywrócono poprzedni motyw kursora.")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "install": install()
    elif args[0] == "apply": raise SystemExit(apply(args[1] if len(args) > 1 else "system", int(args[2]) if len(args) > 2 else 24))
    elif args[0] == "restore": raise SystemExit(restore())
    else: raise SystemExit("Użycie: cursorctl.py install|apply [system|Veyra-Obsidian|Veyra-Pearl] [rozmiar]|restore")
