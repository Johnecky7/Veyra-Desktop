#!/usr/bin/env bash
set -euo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Keep historical data/config paths for in-place upgrades from MacDock/Veyra 0.6.x.
APP_DIR="$HOME/.local/share/macdock-glass"
BIN_DIR="$HOME/.local/bin"
CONFIG_DIR="$HOME/.config/macdock-glass"
AUTOSTART_DIR="$HOME/.config/autostart"
APPLICATIONS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
MOD_DIR="$HOME/.local/share/veyra-shell/mods"
TEMPLATE_DIR="$HOME/Templates"

if [[ "${XDG_SESSION_TYPE:-x11}" == "wayland" ]]; then
  echo "Veyra Desktop wymaga sesji X11 (GTK3/libwnck). Zaloguj się do sesji X11, np. XFCE." >&2
  exit 1
fi
if [[ -z "${DISPLAY:-}" ]]; then
  echo "Nie wykryto DISPLAY. Uruchom instalator w graficznej sesji Ubuntu/XFCE." >&2
  exit 1
fi

VERSION="$(tr -d '\r\n' < "$SOURCE_DIR/VERSION")"
printf '\nVeyra Desktop %s — instalacja i aktualizacja\n\n' "$VERSION"
sudo apt update
sudo apt install -y \
  python3-gi python3-cairo python3-gi-cairo \
  gir1.2-gtk-3.0 gir1.2-wnck-3.0 \
  xfconf xfce4-session xfwm4 xfdesktop4 xfce4-panel xfce4-appfinder xfce4-settings \
  xfce4-power-manager xfce4-notifyd dbus-x11 \
  pulseaudio-utils pavucontrol network-manager network-manager-gnome \
  gir1.2-vte-2.91 fonts-inter fonts-jetbrains-mono fonts-noto-color-emoji papirus-icon-theme \
  gvfs gvfs-backends xdg-utils desktop-file-utils libnotify-bin x11-utils \
  librsvg2-bin x11-apps ffmpeg playerctl

# Ask an older build to remove its pointer overlay before shutting it down.
# Then stop it completely; terminating the owning X11 client destroys any stale
# transparent toplevel windows that might otherwise retain an input shape.
if [[ -f "$APP_DIR/pointerfxctl.py" ]]; then
  /usr/bin/python3 "$APP_DIR/pointerfxctl.py" off >/dev/null 2>&1 || true
fi
pkill -TERM -f '[m]acdock.py' 2>/dev/null || true
for _ in {1..20}; do
  pgrep -f '[m]acdock.py' >/dev/null 2>&1 || break
  sleep 0.1
done
if pgrep -f '[m]acdock.py' >/dev/null 2>&1; then
  pkill -KILL -f '[m]acdock.py' 2>/dev/null || true
  sleep 0.2
fi
# Restore the original XFCE state only after the previous process has stopped,
# so it cannot hide the native panel again while the upgrade is in progress.
if [[ -f "$APP_DIR/shortcutctl.py" ]]; then
  /usr/bin/python3 "$APP_DIR/shortcutctl.py" restore >/dev/null 2>&1 || true
fi
if [[ -f "$APP_DIR/panelctl.py" ]]; then
  /usr/bin/python3 "$APP_DIR/panelctl.py" restore >/dev/null 2>&1 || true
fi
mkdir -p "$APP_DIR" "$BIN_DIR" "$CONFIG_DIR" "$AUTOSTART_DIR" "$APPLICATIONS_DIR" "$ICON_DIR" "$MOD_DIR" "$TEMPLATE_DIR"
install -m 755 "$SOURCE_DIR/macdock.py" "$APP_DIR/macdock.py"
install -m 644 "$SOURCE_DIR/veyra_widgets.py" "$APP_DIR/veyra_widgets.py"
install -m 755 "$SOURCE_DIR/panelctl.py" "$APP_DIR/panelctl.py"
install -m 755 "$SOURCE_DIR/shortcutctl.py" "$APP_DIR/shortcutctl.py"
install -m 755 "$SOURCE_DIR/cursorctl.py" "$APP_DIR/cursorctl.py"
install -m 755 "$SOURCE_DIR/pointerfxctl.py" "$APP_DIR/pointerfxctl.py"
install -m 755 "$SOURCE_DIR/desktopctl.py" "$APP_DIR/desktopctl.py"
install -m 755 "$SOURCE_DIR/wallpaperctl.py" "$APP_DIR/wallpaperctl.py"
install -m 755 "$SOURCE_DIR/veyra_wallpaper.py" "$APP_DIR/veyra_wallpaper.py"
install -m 755 "$SOURCE_DIR/veyra_images.py" "$APP_DIR/veyra_images.py"
install -m 755 "$SOURCE_DIR/updatectl.py" "$APP_DIR/updatectl.py"
install -m 644 "$SOURCE_DIR/VERSION" "$APP_DIR/VERSION"
install -m 755 "$SOURCE_DIR/veyra_files.py" "$APP_DIR/veyra_files.py"
install -m 755 "$SOURCE_DIR/veyra_terminal.py" "$APP_DIR/veyra_terminal.py"
install -m 755 "$SOURCE_DIR/veyra_forge.py" "$APP_DIR/veyra_forge.py"
cp -a "$SOURCE_DIR/assets/." "$APP_DIR/assets/"
for icon in veyra-shell veyra-files veyra-terminal veyra-forge veyra-wallpaper veyra-images; do
  install -m 644 "$SOURCE_DIR/assets/$icon.svg" "$ICON_DIR/$icon.svg"
done
rm -f "$ICON_DIR/macdock-glass.svg"
# Remove legacy bundled mods that could re-enable fullscreen pointer overlays.
rm -f "$MOD_DIR/pointer-motion-blur.json" "$MOD_DIR/pointer-soft-trail.json" "$MOD_DIR/no-pointer-telemetry.json"
rm -f "$MOD_DIR/dock-clock.json" "$MOD_DIR/cursor-obsidian.json" "$MOD_DIR/cursor-pearl.json"
rm -f "$MOD_DIR/motion-opacity.json" "$MOD_DIR/resize-opacity.json" "$MOD_DIR/window-wobble-lite.json"
rm -f "$MOD_DIR/example-soft-motion.json" "$MOD_DIR/show-workspace-icons.json"
rm -f "$MOD_DIR/pointer-motion-blur.json" "$MOD_DIR/pointer-soft-trail.json" "$MOD_DIR/no-pointer-telemetry.json"
for mod in "$SOURCE_DIR"/mods/*.json; do
  [[ -f "$mod" ]] && install -m 644 "$mod" "$MOD_DIR/$(basename "$mod")"
done

if [[ ! -f "$CONFIG_DIR/launchers.json" ]]; then
  install -m 644 "$SOURCE_DIR/launchers.json" "$CONFIG_DIR/launchers.json"
fi
if [[ ! -f "$CONFIG_DIR/settings.json" ]]; then
  install -m 644 "$SOURCE_DIR/settings.json" "$CONFIG_DIR/settings.json"
fi

cat > "$BIN_DIR/veyra-shell" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/macdock.py" "\$@"
EOF
cat > "$BIN_DIR/macdock-glass" <<EOF
#!/usr/bin/env bash
exec "$BIN_DIR/veyra-shell" "\$@"
EOF
cat > "$BIN_DIR/veyra-files" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/veyra_files.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-terminal" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/veyra_terminal.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-forge" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/veyra_forge.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-wallpaper" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/veyra_wallpaper.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-images" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/veyra_images.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-wallpaperctl" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/wallpaperctl.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-update-check" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/updatectl.py" "\$@"
EOF
cat > "$BIN_DIR/veyra-shell-disable-pointer-fx" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/pointerfxctl.py" off
EOF
cat > "$BIN_DIR/veyra-shell-desktop-icons" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/desktopctl.py" "\${1:-status}"
EOF
cat > "$BIN_DIR/veyra-shell-recover-input" <<EOF
#!/usr/bin/env bash
set -u
/usr/bin/python3 "$APP_DIR/pointerfxctl.py" off >/dev/null 2>&1 || true
pkill -TERM -f '[m]acdock.py' 2>/dev/null || true
for _ in {1..15}; do
  pgrep -f '[m]acdock.py' >/dev/null 2>&1 || break
  sleep 0.1
done
if pgrep -f '[m]acdock.py' >/dev/null 2>&1; then
  pkill -KILL -f '[m]acdock.py' 2>/dev/null || true
fi
/usr/bin/python3 "$APP_DIR/shortcutctl.py" restore >/dev/null 2>&1 || true
/usr/bin/python3 "$APP_DIR/panelctl.py" restore >/dev/null 2>&1 || true
xfce4-panel --restart >/dev/null 2>&1 || true
xfdesktop --reload >/dev/null 2>&1 || true
echo 'Veyra zatrzymany. Przywrócono panele i skróty XFCE; pulpit pozostaje obsługiwany przez xfdesktop.'
EOF
for name in veyra-shell-restore-panels macdock-glass-restore-panels; do
  cat > "$BIN_DIR/$name" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/panelctl.py" restore
EOF
done
for name in veyra-shell-restore-shortcuts macdock-glass-restore-shortcuts; do
  cat > "$BIN_DIR/$name" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$APP_DIR/shortcutctl.py" restore
EOF
done
# Register a dedicated Veyra Desktop X11 session (GDM/LightDM/SDDM).
bash "$SOURCE_DIR/register-session.sh"

chmod 755 "$BIN_DIR/veyra-shell" "$BIN_DIR/macdock-glass" "$BIN_DIR/veyra-files" "$BIN_DIR/veyra-terminal" "$BIN_DIR/veyra-forge" \
  "$BIN_DIR/veyra-wallpaper" "$BIN_DIR/veyra-images" "$BIN_DIR/veyra-wallpaperctl" "$BIN_DIR/veyra-update-check" \
  "$BIN_DIR/veyra-shell-restore-panels" "$BIN_DIR/macdock-glass-restore-panels" \
  "$BIN_DIR/veyra-shell-restore-shortcuts" "$BIN_DIR/macdock-glass-restore-shortcuts" \
  "$BIN_DIR/veyra-shell-disable-pointer-fx" "$BIN_DIR/veyra-shell-desktop-icons" "$BIN_DIR/veyra-shell-recover-input"

# Replace the legacy autostart entry instead of starting two shell generations.
rm -f "$AUTOSTART_DIR/macdock-glass.desktop" "$APPLICATIONS_DIR/macdock-glass.desktop"
cat > "$AUTOSTART_DIR/veyra-shell.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Desktop
Comment=Osobna sesja pulpitu Veyra dla X11/XFCE
Exec=$BIN_DIR/veyra-shell
Icon=veyra-shell
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
cat > "$APPLICATIONS_DIR/veyra-shell.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Desktop
Comment=Osobna sesja pulpitu Veyra dla X11/XFCE
Exec=$BIN_DIR/veyra-shell
Icon=veyra-shell
Terminal=false
Categories=Utility;DesktopSettings;
EOF
cat > "$APPLICATIONS_DIR/veyra-files.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Files
Comment=Menadżer plików Veyra
Exec=$BIN_DIR/veyra-files %U
Icon=veyra-files
Terminal=false
Categories=System;FileTools;FileManager;
EOF
cat > "$APPLICATIONS_DIR/veyra-terminal.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Terminal
Comment=Terminal Veyra oparty na VTE
Exec=$BIN_DIR/veyra-terminal
Icon=veyra-terminal
Terminal=false
Categories=System;TerminalEmulator;
EOF
cat > "$APPLICATIONS_DIR/veyra-forge.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Forge
Comment=Menadżer modów i personalizacji XFCE
Exec=$BIN_DIR/veyra-forge
Icon=veyra-forge
Terminal=false
Categories=Utility;Settings;DesktopSettings;
EOF
cat > "$APPLICATIONS_DIR/veyra-wallpaper.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Wallpaper
Comment=Tapety, Live Scene i ustawienia tła
Exec=$BIN_DIR/veyra-wallpaper
Icon=veyra-wallpaper
Terminal=false
Categories=Utility;Settings;DesktopSettings;
EOF
cat > "$APPLICATIONS_DIR/veyra-images.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Veyra Images
Comment=Przeglądarka obrazów Veyra
Exec=$BIN_DIR/veyra-images %f
Icon=veyra-images
Terminal=false
Categories=Graphics;Viewer;
MimeType=image/png;image/jpeg;image/webp;image/bmp;image/gif;image/tiff;
EOF

# XFCE's native desktop menu reads this file as a "Create Document" template.
if [[ ! -e "$TEMPLATE_DIR/Nowy dokument.txt" ]]; then
  printf 'Witaj w Veyra!\n' > "$TEMPLATE_DIR/Nowy dokument.txt"
fi

# Desktop icons stay managed by xfdesktop itself; Veyra never places a full-screen window over the desktop.
/usr/bin/python3 "$APP_DIR/desktopctl.py" enable || echo "Nie udało się włączyć wszystkich ikon pulpitu; można ponowić: veyra-shell-desktop-icons enable."
/usr/bin/python3 "$APP_DIR/cursorctl.py" install || echo "Pominięto opcjonalne kursory Veyra; instalacja powłoki będzie kontynuowana."
/usr/bin/python3 "$APP_DIR/shortcutctl.py" install

fc-cache -f >/dev/null 2>&1 || true
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true; fi
if command -v gtk-update-icon-cache >/dev/null 2>&1 && [[ -f "$HOME/.local/share/icons/hicolor/index.theme" ]]; then
  gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
fi

printf '\nZainstalowano Veyra Desktop %s.\n' "$(tr -d '\r\n' < "$SOURCE_DIR/VERSION")"
printf 'Osobna sesja Veyra Desktop jest dostępna na ekranie logowania (wyloguj się i wybierz „Veyra Desktop”).\n'
printf 'Uruchom powłokę w bieżącej sesji XFCE: veyra-shell\n'
printf 'Uruchom w tle: veyra-shell --background\n'
printf 'Zamknij i przywróć XFCE: veyra-shell --quit\n'
printf 'Veyra Forge (modyfikacje): veyra-forge\n'
printf 'Veyra Files: veyra-files · Veyra Terminal: veyra-terminal · Veyra Images: veyra-images · Veyra Wallpaper: veyra-wallpaper\n'
printf 'Przywrócenie paneli XFCE: veyra-shell-restore-panels\n'
printf 'Przywrócenie skrótów: veyra-shell-restore-shortcuts\n'
printf 'Awaryjne odzyskanie klikania i paneli: veyra-shell-recover-input\n'
printf 'Ikony pulpitu: veyra-shell-desktop-icons enable|restore|status\n'
printf 'Przywrócenie poprzedniej tapety: veyra-wallpaperctl restore\n'
printf 'Pełnoekranowe nakładki kursora i przejść zostały usunięte — kliknięcia pulpitu pozostają w XFCE.\n'
printf 'Ustawienia i przypięte aplikacje zachowano w: %s\n' "$CONFIG_DIR"
printf '\nSuper otwiera przegląd okien i pulpitów. Logo Veyra otwiera launcher aplikacji.\n'
printf 'Pogoda i zegar są na górnym pasku; monitor GPU jest na dole docka. Tapeta Aurora wspiera tryb Ambient i pokaz klatek z wideo.\n'
printf 'Veyra Forge zawiera uporządkowane ustawienia i bezpieczny katalog rozszerzeń JSON. Aktualizacje GitHub konfiguruje się w Update Center.\n\n'
