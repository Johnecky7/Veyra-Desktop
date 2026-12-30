#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$HOME/.local/share/macdock-glass"
BIN_DIR="$HOME/.local/bin"
rm -f "$HOME/.config/autostart/veyra-shell.desktop" "$HOME/.config/autostart/macdock-glass.desktop"
rm -f "$HOME/.local/share/applications/veyra-shell.desktop" "$HOME/.local/share/applications/macdock-glass.desktop"
rm -f "$HOME/.local/share/applications/veyra-files.desktop" "$HOME/.local/share/applications/veyra-terminal.desktop" "$HOME/.local/share/applications/veyra-forge.desktop" "$HOME/.local/share/applications/veyra-wallpaper.desktop" "$HOME/.local/share/applications/veyra-images.desktop"
if [[ -x "$APP_DIR/pointerfxctl.py" ]]; then /usr/bin/python3 "$APP_DIR/pointerfxctl.py" off >/dev/null 2>&1 || true; fi
pkill -TERM -f '[c]ursorfx.py shake' 2>/dev/null || true
pkill -TERM -f '[m]acdock.py' 2>/dev/null || true
pkill -TERM -f '[v]eyra_wayland_shell.py' 2>/dev/null || true
for _ in {1..15}; do
  pgrep -f '[m]acdock.py' >/dev/null 2>&1 || pgrep -f '[v]eyra_wayland_shell.py' >/dev/null 2>&1 || break
  sleep 0.1
done
if pgrep -f '[m]acdock.py' >/dev/null 2>&1; then pkill -KILL -f '[m]acdock.py' 2>/dev/null || true; fi
if pgrep -f '[v]eyra_wayland_shell.py' >/dev/null 2>&1; then pkill -KILL -f '[v]eyra_wayland_shell.py' 2>/dev/null || true; fi
if [[ -x "$APP_DIR/shortcutctl.py" ]]; then /usr/bin/python3 "$APP_DIR/shortcutctl.py" restore || true; fi
if [[ -x "$APP_DIR/cursorctl.py" ]]; then /usr/bin/python3 "$APP_DIR/cursorctl.py" restore || true; fi
if [[ -x "$APP_DIR/panelctl.py" ]]; then /usr/bin/python3 "$APP_DIR/panelctl.py" restore || true; fi
if [[ -x "$APP_DIR/wallpaperctl.py" ]]; then /usr/bin/python3 "$APP_DIR/wallpaperctl.py" restore || true; fi
python3 - <<'PYRESET' 2>/dev/null || true
import json
from pathlib import Path
p = Path.home() / ".config/macdock-glass/settings.json"
if p.exists():
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        data["wallpaper_v080_initialized"] = False
        data["wallpaper_mode"] = "ambient"
        data["wallpaper_file"] = ""
        data["wallpaper_playlist"] = []
        data["wallpaper_index"] = 0
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
PYRESET
if [[ -x "$APP_DIR/desktopctl.py" ]]; then /usr/bin/python3 "$APP_DIR/desktopctl.py" restore || true; fi
pkill -f '[v]eyra_files.py' 2>/dev/null || true
pkill -f '[v]eyra_terminal.py' 2>/dev/null || true
pkill -f '[v]eyra_forge.py' 2>/dev/null || true
pkill -f '[v]eyra_wallpaper.py' 2>/dev/null || true
pkill -f '[v]eyra_images.py' 2>/dev/null || true
rm -f "$BIN_DIR/veyra-shell" "$BIN_DIR/veyra-wayland-shell" "$BIN_DIR/macdock-glass" "$BIN_DIR/veyra-files" "$BIN_DIR/veyra-terminal" "$BIN_DIR/veyra-forge" "$BIN_DIR/veyra-shell-disable-pointer-fx" "$BIN_DIR/veyra-shell-desktop-icons" "$BIN_DIR/veyra-shell-recover-input" "$BIN_DIR/veyra-wallpaper" "$BIN_DIR/veyra-images" "$BIN_DIR/veyra-wallpaperctl" "$BIN_DIR/veyra-update-check"
rm -f "$BIN_DIR/veyra-shell-restore-panels" "$BIN_DIR/veyra-shell-restore-shortcuts"
rm -f "$BIN_DIR/macdock-glass-restore-panels" "$BIN_DIR/macdock-glass-restore-shortcuts"
rm -rf "$APP_DIR"
# Keep the user's custom Forge mods; remove only bundled Veyra mod definitions.
rm -f "$HOME/.local/share/veyra-shell/mods"/*.json
rmdir "$HOME/.local/share/veyra-shell/mods" "$HOME/.local/share/veyra-shell" 2>/dev/null || true
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/veyra-shell.svg"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/veyra-files.svg"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/veyra-terminal.svg"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/veyra-forge.svg"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/veyra-wallpaper.svg"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/veyra-images.svg"
rm -rf "$HOME/.local/share/icons/Veyra-Obsidian" "$HOME/.local/share/icons/Veyra-Pearl" "$HOME/.local/share/icons/Veyra"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/macdock-glass.svg"
# The X-session entry is system-wide. Keep it while any other local account
# still has its own Veyra session implementation installed.
OTHER_VEYRA_USERS=0
if command -v getent >/dev/null 2>&1; then
  while IFS=: read -r _ _ _ _ _ OTHER_HOME _; do
    [[ -n "$OTHER_HOME" && "$OTHER_HOME" != "$HOME" ]] || continue
    if [[ -x "$OTHER_HOME/.local/share/macdock-glass/assets/veyra-desktop/veyra-session" || -f "$OTHER_HOME/.local/share/macdock-glass/veyra_wayland_shell.py" ]]; then
      OTHER_VEYRA_USERS=1
      break
    fi
  done < <(getent passwd)
fi
if [[ "$OTHER_VEYRA_USERS" -eq 0 ]] && command -v sudo >/dev/null 2>&1; then
  sudo rm -f /usr/share/xsessions/veyra.desktop /usr/local/bin/veyra-session \
    /usr/share/wayland-sessions/veyra-wayland.desktop /usr/local/bin/veyra-wayland-session || \
    echo "Nie udało się usunąć wszystkich globalnych wpisów sesji Veyra. Sprawdź /usr/share/{x,wayland}-sessions oraz /usr/local/bin." >&2
else
  echo "Zachowano systemową sesję Veyra Desktop, ponieważ korzysta z niej inne konto użytkownika."
fi
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true; fi
cat <<'EOF'
Veyra Desktop, Veyra Shell i Veyra Forge zostały usunięte.
Twoje ustawienia i przypięte aplikacje w ~/.config/macdock-glass pozostawiono na miejscu.
Panele XFCE i poprzednie skróty zostały przywrócone (o ile istnieją kopie zapasowe).
EOF
