#!/usr/bin/env bash
set +e
printf 'Veyra Desktop system diagnostic\n===============================\n'
printf 'Version: %s\n' "$(cat "$(dirname "${BASH_SOURCE[0]}")/VERSION" 2>/dev/null || echo unknown)"
printf 'Session: %s\n' "${XDG_SESSION_TYPE:-unknown}"
printf 'DISPLAY: %s\n' "${DISPLAY:-missing}"
printf 'Desktop: %s\n' "${XDG_CURRENT_DESKTOP:-unknown}"
printf 'Veyra session mode: %s\n' "${VEYRA_SESSION_MODE:-not-set}"
if [[ -x "$HOME/.local/share/macdock-glass/assets/veyra-desktop/veyra-session" && -f /usr/share/xsessions/veyra.desktop && -x /usr/local/bin/veyra-session ]]; then
  echo '[OK] Veyra Desktop login session is registered'
else
  echo '[MISSING] Veyra Desktop login session registration (run install.sh)'
fi
for bin in python3 xfconf-query xfce4-panel pactl nmcli veyra-shell veyra-files veyra-terminal veyra-forge veyra-wallpaper veyra-images ffmpeg nvidia-smi rsvg-convert xcursorgen; do
  command -v "$bin" >/dev/null 2>&1 && printf '[OK] %s\n' "$bin" || printf '[MISSING] %s\n' "$bin"
done
python3 - <<'PY'
mods = ['gi', 'cairo']
for name in mods:
    try:
        __import__(name)
        print(f'[OK] Python module {name}')
    except Exception as exc:
        print(f'[MISSING] Python module {name}: {exc}')
try:
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    print('[OK] GTK 3 introspection')
except Exception as exc:
    print(f'[MISSING] GTK 3 introspection: {exc}')
try:
    import gi
    gi.require_version('Wnck', '3.0')
    from gi.repository import Wnck
    print('[OK] libwnck introspection')
except Exception as exc:
    print(f'[MISSING] libwnck introspection: {exc}')
try:
    import gi
    gi.require_version('Vte', '2.91')
    from gi.repository import Vte
    print('[OK] VTE 2.91 introspection')
except Exception as exc:
    print(f'[MISSING] VTE 2.91 introspection: {exc}')
PY
printf '\nWallpaper: \n'
veyra-wallpaperctl status 2>/dev/null || true
printf '\nMemory snapshot (local only):\n'
free -h 2>/dev/null | sed -n '1,3p'
printf '\nVeyra mod catalog:\n'
find "$HOME/.local/share/veyra-shell/mods" -maxdepth 1 -name '*.json' ! -name example-mod.json 2>/dev/null | wc -l | awk '{print "Installed first-party mod definitions: " $1}'
printf '\nFonts:\n'
fc-match Inter 2>/dev/null | head -n 1
fc-match 'JetBrains Mono' 2>/dev/null | head -n 1
printf '\nAudio server:\n'
pactl info 2>/dev/null | sed -n '1,5p'
printf '\nXFCE panels (autohide properties):\n'
xfconf-query -c xfce4-panel -lv 2>/dev/null | grep -E '/panels/panel-[0-9]+/autohide-behavior' || true
