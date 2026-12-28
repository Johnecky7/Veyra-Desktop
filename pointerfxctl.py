#!/usr/bin/env python3
"""Emergency switch for Veyra's optional pointer overlay."""
from __future__ import annotations
import json
import socket
import sys
from pathlib import Path

HOME = Path.home()
CONFIG = HOME / ".config/macdock-glass"
SETTINGS = CONFIG / "settings.json"
SOCKET = HOME / ".cache/macdock-glass/control.sock"


def disable() -> int:
    CONFIG.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data["pointer_trail"] = False
    tmp = SETTINGS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(SETTINGS)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.4)
            sock.sendto(b"disable-pointer-fx", str(SOCKET))
        print("Wyłączono Pointer FX i wysłano polecenie do działającego Veyra.")
    except OSError:
        print("Zapisano pointer_trail=false. Uruchom ponownie Veyra Shell, aby usunąć nakładkę.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("off", "disable"):
        raise SystemExit(disable())
    print("Użycie: pointerfxctl.py off")
    raise SystemExit(2)
