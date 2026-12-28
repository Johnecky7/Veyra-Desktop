#!/usr/bin/env python3
"""Safely hide XFCE panels, apply optional XFWM motion feedback and restore settings."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

CONFIG = Path.home() / ".config" / "macdock-glass"
BACKUP = CONFIG / "xfce-panels-backup.json"
MOTION_BACKUP = CONFIG / "xfwm-motion-backup.json"
SETTINGS = CONFIG / "settings.json"
MOTION_PROPERTIES = {
    "/general/move_opacity": (88, "int"),
    "/general/resize_opacity": (93, "int"),
}


def command(args: list[str], timeout: float = 4):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def query_panel_properties():
    result = command(["xfconf-query", "-c", "xfce4-panel", "-lv"])
    if not result or result.returncode != 0:
        return {}
    values = {}
    for line in result.stdout.splitlines():
        match = re.match(r"\s*(/panels/panel-\d+/autohide-behavior)\s+(.+?)\s*$", line)
        if match:
            values[match.group(1)] = match.group(2).strip()
    return values


def query_property(channel: str, prop: str) -> str | None:
    result = command(["xfconf-query", "-c", channel, "-p", prop])
    if result is None or result.returncode != 0:
        return None
    return result.stdout.strip()


def write_property(channel: str, prop: str, value: str, value_type: str = "int") -> bool:
    result = command(["xfconf-query", "-c", channel, "-p", prop, "-s", value])
    if result is not None and result.returncode == 0:
        return True
    result = command(["xfconf-query", "-c", channel, "-p", prop, "--create", "-t", value_type, "-s", value])
    return bool(result is not None and result.returncode == 0)


def backup_motion_properties() -> dict:
    """Store original values exactly once, including properties not yet created."""
    CONFIG.mkdir(parents=True, exist_ok=True)
    if MOTION_BACKUP.exists():
        try:
            saved = json.loads(MOTION_BACKUP.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                return saved
        except (OSError, json.JSONDecodeError):
            pass
    values = {}
    for prop, (_target, value_type) in MOTION_PROPERTIES.items():
        value = query_property("xfwm4", prop)
        values[prop] = {"exists": value is not None, "value": value, "type": value_type}
    data = {"version": 1, "properties": values}
    temp = MOTION_BACKUP.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(MOTION_BACKUP)
    return data


def apply_motion_effects(enabled: bool) -> int:
    """Compatibility shim: 0.9 removed opacity-only Wobble and never changes XFWM."""
    restore_motion_effects()
    print("Wobble Lite został wycofany; przywrócono oryginalną przezroczystość okien XFWM.")
    return 0


def configure_motion_effects():
    """Deprecated compatibility function; do not modify XFWM opacity."""
    restore_motion_effects()
    return 0


def restore_motion_effects():
    if not MOTION_BACKUP.exists():
        return
    try:
        saved = json.loads(MOTION_BACKUP.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        saved = {}
    properties = saved.get("properties") if isinstance(saved, dict) else None
    # Backward compatibility with 0.7.4's flat {property: value} backup.
    if not isinstance(properties, dict):
        properties = {
            prop: {"exists": True, "value": value, "type": "int"}
            for prop, value in (saved.items() if isinstance(saved, dict) else [])
            if prop in MOTION_PROPERTIES
        }
    for prop, record in properties.items():
        if prop not in MOTION_PROPERTIES:
            continue
        if isinstance(record, dict):
            exists, value = bool(record.get("exists")), record.get("value")
            value_type = str(record.get("type", "int"))
        else:
            exists, value, value_type = record is not None, record, "int"
        if exists and value is not None:
            write_property("xfwm4", prop, str(value), value_type)
        else:
            command(["xfconf-query", "-c", "xfwm4", "-p", prop, "-r"])


def hide() -> int:
    CONFIG.mkdir(parents=True, exist_ok=True)
    # 0.9 no longer changes XFWM move/resize opacity: that was not a real
    # wobble animation and could make dragged windows look broken. Restore any
    # values changed by previous releases before hiding the native panel.
    restore_motion_effects()
    current = query_panel_properties()
    if current and not BACKUP.exists():
        temp = BACKUP.with_suffix(".json.tmp")
        temp.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(BACKUP)
    for prop in current:
        command(["xfconf-query", "-c", "xfce4-panel", "-p", prop, "-s", "2"])
    result = command(["xfce4-panel", "--quit"])
    if result is None:
        print("Nie znaleziono xfce4-panel; pomijam wyłączanie starego panelu.")
    elif result.returncode != 0:
        print("Nie udało się wyłączyć xfce4-panel; ustawiono autoukrywanie.")
    else:
        print("Stary panel XFCE został wyłączony. Ustawienia zachowano.")
    if current:
        print("Kopia ustawień:", BACKUP)
    return 0


def restore() -> int:
    if BACKUP.exists():
        try:
            saved = json.loads(BACKUP.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = {}
        for prop, value in saved.items() if isinstance(saved, dict) else []:
            command(["xfconf-query", "-c", "xfce4-panel", "-p", prop, "-s", str(value)])
    restore_motion_effects()
    result = command(["xfce4-panel", "--restart"])
    if result is None:
        print("Nie znaleziono xfce4-panel. Uruchom je ponownie ręcznie.")
    else:
        print("Przywrócono panel XFCE i zapisane ustawienia autoukrywania.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("hide", "restore"):
        raise SystemExit(hide() if sys.argv[1] == "hide" else restore())
    if len(sys.argv) == 3 and sys.argv[1] == "motion" and sys.argv[2] in ("on", "off"):
        raise SystemExit(apply_motion_effects(sys.argv[2] == "on"))
    print("Użycie: panelctl.py hide|restore|motion on|off")
    raise SystemExit(2)
