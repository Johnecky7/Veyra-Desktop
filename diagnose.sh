#!/usr/bin/env bash
set +e
printf 'Veyra Desktop system diagnostic\n===============================\n'
printf 'Version: %s\n' "$(cat "$(dirname "${BASH_SOURCE[0]}")/VERSION" 2>/dev/null || echo unknown)"
printf 'Session: %s\n' "${XDG_SESSION_TYPE:-unknown}"
printf 'Desktop: %s\n' "${XDG_CURRENT_DESKTOP:-unknown}"
printf 'Wayland display: %s\n' "${WAYLAND_DISPLAY:-missing}"
printf 'X11 display: %s\n' "${DISPLAY:-not-set}"
printf 'Compositor: %s\n' "$(pgrep -a labwc | head -n 1 || echo not-running)"
if [[ -f /usr/share/wayland-sessions/veyra-wayland.desktop && -x /usr/local/bin/veyra-wayland-session ]]; then
  echo '[OK] Veyra Wayland login session is registered'
else
  echo '[MISSING] Veyra Wayland login session registration (run ./install.sh)'
fi
for bin in python3 labwc swaybg wofi mako alacritty playerctl veyra-wayland-shell; do
  command -v "$bin" >/dev/null 2>&1 && printf '[OK] %s\n' "$bin" || printf '[MISSING] %s\n' "$bin"
done
python3 -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("GtkLayerShell", "0.1"); from gi.repository import Gtk, GtkLayerShell; print("[OK] GTK 3 + GTK Layer Shell introspection"); print("[INFO] layer-shell protocol supported:", GtkLayerShell.is_supported())' 2>&1 || echo '[MISSING] GTK Layer Shell Python introspection'
printf '\nMemory snapshot (local only):\n'
free -h 2>/dev/null | sed -n '1,3p'
printf '\nVeyra process snapshot:\n'
ps -u "$(id -un)" -o pid,rss,comm --sort=-rss 2>/dev/null | awk 'NR==1 || /veyra|labwc|mako|swaybg/ {print}' | head -n 12
printf '\nUpdate channel: %s\n' "$(python3 -c 'import json,pathlib; p=pathlib.Path.home()/".config/macdock-glass/settings.json"; d=json.loads(p.read_text()) if p.exists() else {}; print(d.get("update_repo","Johnecky7/Veyra-Desktop"))' 2>/dev/null)"
