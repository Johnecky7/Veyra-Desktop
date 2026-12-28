#!/usr/bin/env python3
"""Install/restore XFCE global shortcuts for Veyra Shell, preserving prior values."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

BACKUP = Path.home() / ".config" / "macdock-glass" / "shortcuts-backup.json"
CHANNEL = "xfce4-keyboard-shortcuts"
BIN = Path.home() / ".local" / "bin" / "veyra-shell"
STRING_BINDINGS = {
    "/commands/custom/Super_L": f"{BIN} --overview",
    "/commands/custom/Super_R": f"{BIN} --overview",
    "/commands/custom/<Alt>Tab": f"{BIN} --switcher",
    "/commands/custom/<Alt><Shift>Tab": f"{BIN} --switcher-back",
    # Empty custom XFWM values override the built-in Alt+Tab grabs.
    "/xfwm4/custom/<Alt>Tab": "",
    "/xfwm4/custom/<Alt><Shift>Tab": "",
}
BOOL_BINDINGS = {
    "/commands/custom/override": "true",
    "/xfwm4/custom/override": "true",
}
ALL_PATHS = tuple(STRING_BINDINGS) + tuple(BOOL_BINDINGS)


def call(args: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def query(path: str) -> str | None:
    result = call(["xfconf-query", "-c", CHANNEL, "-p", path])
    if result is None or result.returncode != 0:
        return None
    return result.stdout.rstrip("\n")


def write(path: str, value: str, value_type: str) -> bool:
    result = call(["xfconf-query", "-c", CHANNEL, "-p", path, "-s", value])
    if result is not None and result.returncode == 0:
        return True
    result = call(["xfconf-query", "-c", CHANNEL, "-p", path, "--create", "-t", value_type, "-s", value])
    return bool(result is not None and result.returncode == 0)


def backup_missing_values() -> None:
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    try:
        saved = json.loads(BACKUP.read_text(encoding="utf-8")) if BACKUP.exists() else {}
        if not isinstance(saved, dict):
            saved = {}
    except (OSError, json.JSONDecodeError):
        saved = {}
    changed = False
    for path in ALL_PATHS:
        if path not in saved:
            value = query(path)
            saved[path] = {
                "exists": value is not None,
                "value": value,
                "type": "bool" if path in BOOL_BINDINGS else "string",
            }
            changed = True
    if changed or not BACKUP.exists():
        BACKUP.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")


def install() -> int:
    backup_missing_values()
    failed = []
    for path, value in STRING_BINDINGS.items():
        if not write(path, value, "string"):
            failed.append(path)
    for path, value in BOOL_BINDINGS.items():
        if not write(path, value, "bool"):
            failed.append(path)
    if failed:
        print("Nie udało się ustawić części skrótów XFCE:", ", ".join(failed))
        print("Sprawdź: xfconf-query -c xfce4-keyboard-shortcuts -lv")
        return 1
    print("Skróty Veyra Shell ustawione: Win/Super = przegląd okien (Overview), Alt+Tab = następne okno, Alt+Shift+Tab = poprzednie.")
    print("Włączono niestandardowe mapowania XFCE, a poprzednie wartości zapisano w:", BACKUP)
    return 0


def restore() -> int:
    if not BACKUP.exists():
        print("Nie ma kopii zapasowej skrótów MacDock.")
        return 0
    try:
        saved = json.loads(BACKUP.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    for path in ALL_PATHS:
        old = saved.get(path)
        # Backward compatibility with the earlier flat string/null backup format.
        if isinstance(old, dict):
            exists = bool(old.get("exists"))
            value = old.get("value")
            value_type = old.get("type", "string")
        else:
            exists = old is not None
            value = old
            value_type = "bool" if path in BOOL_BINDINGS else "string"
        if not exists:
            call(["xfconf-query", "-c", CHANNEL, "-p", path, "-r"])
        elif value is not None:
            if not write(path, str(value), value_type):
                print(f"Nie udało się przywrócić {path}.", file=sys.stderr)
    print("Przywrócono poprzednie skróty klawiaturowe XFCE.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("install", "restore"):
        print("Użycie: shortcutctl.py install|restore")
        raise SystemExit(2)
    raise SystemExit(install() if sys.argv[1] == "install" else restore())
