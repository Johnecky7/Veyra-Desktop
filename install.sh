#!/usr/bin/env bash
set -Eeuo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/macdock-glass"
BIN_DIR="$HOME/.local/bin"
CONFIG_DIR="$HOME/.config/veyra/labwc"
STATE_DIR="$HOME/.local/state/veyra"
SESSION_DIR="/usr/share/wayland-sessions"

fail() { printf '\nVeyra Wayland installer: %s\n' "$1" >&2; exit 1; }
info() { printf '\n==> %s\n' "$1"; }

[[ "${EUID:-$(id -u)}" -ne 0 ]] || fail "Uruchom instalator jako zwykły użytkownik, bez sudo przed ./install.sh."
[[ -f "$SOURCE_DIR/VERSION" && -f "$SOURCE_DIR/veyra_wayland_shell.py" ]] || fail "Uruchom instalator z pełnej paczki Veyra Desktop."

VERSION="$(tr -d '\r\n' < "$SOURCE_DIR/VERSION")"
case "$VERSION" in
  0.12.*) ;;
  *) fail "Ten instalator jest przeznaczony dla wydania Wayland 0.12.x (znaleziono $VERSION)." ;;
esac

if [[ "${XDG_SESSION_TYPE:-}" == "wayland" && -z "${WAYLAND_DISPLAY:-}" ]]; then
  fail "Zmienna WAYLAND_DISPLAY jest pusta. Zaloguj się do zwykłej sesji graficznej przed instalacją."
fi

install_dependencies() {
  local os_id os_like
  os_id="$(. /etc/os-release 2>/dev/null; printf '%s' "${ID:-unknown}")"
  os_like="$(. /etc/os-release 2>/dev/null; printf '%s' "${ID_LIKE:-}")"
  info "Wykryto dystrybucję: $os_id ${os_like}"

  if command -v rpm-ostree >/dev/null 2>&1; then
    info "System atomowy rpm-ostree wykryty. Nie wykonuję automatycznego warstwowania pakietów."
    cat <<'EOF'
To wydanie nie instaluje jeszcze automatycznie sesji Veyra na Bazzite/Silverblue/Kinoite.
Warstwowanie kompozytora wymaga pakietu systemowego oraz restartu wdrożenia;
na systemach atomowych zalecamy dostarczenie sesji jako pakietu RPM albo obrazu OCI.
Instalator przerywa, aby nie zmieniać obrazu systemu bez osobnego potwierdzenia.
EOF
    return 42
  elif command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y labwc swaybg wofi mako-notifier alacritty libgtk-3-0 python3-gi python3-cairo \
      gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 playerctl xdg-utils xdg-desktop-portal xdg-desktop-portal-wlr
  elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y labwc swaybg wofi mako alacritty gtk3 gtk-layer-shell python3-gobject \
      python3-cairo playerctl xdg-utils xdg-desktop-portal xdg-desktop-portal-wlr
  elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -S --needed --noconfirm labwc swaybg wofi mako alacritty gtk3 gtk-layer-shell \
      python-gobject python-cairo playerctl xdg-utils xdg-desktop-portal xdg-desktop-portal-wlr
  elif command -v zypper >/dev/null 2>&1; then
    sudo zypper --non-interactive install labwc swaybg wofi mako alacritty gtk3 libgtk-layer-shell0 \
      typelib-1_0-GtkLayerShell-0_1 python3-gobject python3-cairo playerctl xdg-utils xdg-desktop-portal
  else
    fail "Nie rozpoznano apt, dnf, pacman ani zypper. Zainstaluj ręcznie labwc, GTK3, PyGObject, GTK Layer Shell, swaybg, wofi, mako (Debian/Ubuntu: mako-notifier) i playerctl."
  fi
}

install_dependencies || {
  code=$?
  [[ "$code" -eq 42 ]] && exit 42
  exit "$code"
}

for dep in labwc playerctl alacritty; do
  command -v "$dep" >/dev/null 2>&1 || fail "Po instalacji nadal brakuje programu: $dep. Sprawdź repozytoria dystrybucji."
done

# Confirm the GTK Layer Shell introspection module can be loaded on the target host.
python3 - <<'PY' || fail "Python GTK Layer Shell nie jest dostępny. Sprawdź pakiet introspekcji GTK Layer Shell dla swojej dystrybucji."
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gtk, GtkLayerShell
print('GTK Layer Shell: OK')
PY

info "Instaluję pliki użytkownika Veyra $VERSION"
mkdir -p "$APP_DIR" "$BIN_DIR" "$CONFIG_DIR" "$STATE_DIR" "$HOME/.cache"
for filename in macdock.py panelctl.py shortcutctl.py cursorctl.py cursorfx.py pointerfxctl.py desktopctl.py \
  wallpaperctl.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_files.py \
  veyra_terminal.py veyra_forge.py veyra_widgets.py veyra_wayland_shell.py VERSION; do
  [[ -f "$SOURCE_DIR/$filename" ]] && install -m 755 "$SOURCE_DIR/$filename" "$APP_DIR/$filename"
done
cp -a "$SOURCE_DIR/assets/." "$APP_DIR/assets/"
cp -a "$SOURCE_DIR/mods/." "$APP_DIR/mods/" 2>/dev/null || true

cat > "$BIN_DIR/veyra-wayland-shell" <<EOF
#!/usr/bin/env bash
export GDK_BACKEND=wayland
exec /usr/bin/python3 "$APP_DIR/veyra_wayland_shell.py" "\$@"
EOF
chmod 755 "$BIN_DIR/veyra-wayland-shell"

# Preserve existing labwc configuration if present; Veyra uses its own config directory.
for cfg in rc.xml menu.xml autostart; do
  if [[ ! -e "$CONFIG_DIR/$cfg" ]]; then
    install -m 644 "$SOURCE_DIR/assets/veyra-wayland/$cfg" "$CONFIG_DIR/$cfg"
  fi
done
chmod 755 "$CONFIG_DIR/autostart"

# Install Veyra's greeter session. This is the only system-wide file registration.
info "Rejestruję sesję Veyra Desktop (Wayland)"
command -v sudo >/dev/null 2>&1 || fail "Brakuje sudo do zarejestrowania sesji logowania."
sudo -v
sudo install -D -m 755 "$SOURCE_DIR/veyra-wayland-session" /usr/local/bin/veyra-wayland-session
sudo install -D -m 644 "$SOURCE_DIR/veyra-wayland.desktop" "$SESSION_DIR/veyra-wayland.desktop"
if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$SESSION_DIR/veyra-wayland.desktop" || fail "Wpis sesji Wayland nie przeszedł desktop-file-validate."
fi

# Keep the old X11 session available as a fallback, but do not autostart it inside Wayland.
rm -f "$HOME/.config/autostart/veyra-shell.desktop" "$HOME/.config/autostart/macdock-glass.desktop"

if [[ ! -f "$HOME/.config/macdock-glass/settings.json" ]]; then
  install -D -m 644 "$SOURCE_DIR/settings.json" "$HOME/.config/macdock-glass/settings.json"
fi

printf '\nVeyra Desktop %s zainstalowana jako osobna sesja Wayland.\n' "$VERSION"
printf 'Wyloguj się i na ekranie logowania wybierz: Veyra Desktop (Wayland).\n'
printf 'Kompozytor: labwc. Powłoka: natywne powierzchnie Wayland / GTK Layer Shell.\n'
printf 'X11 nie jest wymagany przez sesję Veyra. XWayland nie jest instalowany przez ten skrypt.\n'
printf 'Aktualizacje powłoki pojawią się w przycisku „Aktualizuj” na górnym pasku.\n'

# When installing a hotfix from inside the Veyra Wayland session, restart only
# the shell client so the newly installed panel/dock code is loaded immediately.
if [[ "${XDG_SESSION_TYPE:-}" == "wayland" && -n "${WAYLAND_DISPLAY:-}" ]]; then
  pkill -TERM -f '[v]eyra_wayland_shell.py' 2>/dev/null || true
  for _ in {1..20}; do
    pgrep -f '[v]eyra_wayland_shell.py' >/dev/null 2>&1 || break
    sleep 0.1
  done
  nohup "$BIN_DIR/veyra-wayland-shell" >>"$HOME/.cache/veyra-wayland-shell.log" 2>&1 </dev/null &
  printf 'Ponownie uruchomiono powłokę Wayland z nowymi plikami.\n'
fi
