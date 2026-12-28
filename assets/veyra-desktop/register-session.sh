#!/usr/bin/env bash
set -Eeuo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/macdock-glass"
SESSION_FILES_DIR="$APP_DIR/assets/veyra-desktop"
SYSTEM_LAUNCHER="/usr/local/bin/veyra-session"
SESSION_ENTRY="/usr/share/xsessions/veyra.desktop"

fail() { printf '\nVeyra Desktop: %s\n' "$1" >&2; exit 1; }

[[ "${EUID:-$(id -u)}" -ne 0 ]] || fail "Uruchom ten skrypt na zwykłym koncie użytkownika, nie przez sudo."
[[ -f "$SOURCE_DIR/veyra-session" ]] || fail "Brakuje pliku veyra-session w pakiecie."
[[ -f "$SOURCE_DIR/veyra-session-launcher" ]] || fail "Brakuje systemowego launchera sesji."
[[ -f "$SOURCE_DIR/veyra-session.desktop" ]] || fail "Brakuje wpisu sesji Veyra Desktop."
command -v sudo >/dev/null 2>&1 || fail "Brakuje sudo; nie można zarejestrować sesji w menedżerze logowania."

if ! command -v startxfce4 >/dev/null 2>&1; then
  command -v apt-get >/dev/null 2>&1 || fail "Brakuje startxfce4. Zainstaluj xfce4-session, xfwm4, xfdesktop4 i xfce4-settings dla swojej dystrybucji."
  sudo apt-get update
  sudo apt-get install -y xfce4-session xfwm4 xfdesktop4 xfce4-settings dbus-x11
fi

sudo -v
mkdir -p "$SESSION_FILES_DIR"
if [[ "$SOURCE_DIR" != "$SESSION_FILES_DIR" ]]; then
  install -m 755 "$SOURCE_DIR/veyra-session" "$SESSION_FILES_DIR/veyra-session"
  install -m 755 "$SOURCE_DIR/veyra-session-launcher" "$SESSION_FILES_DIR/veyra-session-launcher"
  install -m 755 "$SOURCE_DIR/register-session.sh" "$SESSION_FILES_DIR/register-session.sh"
  install -m 644 "$SOURCE_DIR/veyra-session.desktop" "$SESSION_FILES_DIR/veyra-session.desktop"
fi
sudo install -D -m 755 "$SESSION_FILES_DIR/veyra-session-launcher" "$SYSTEM_LAUNCHER"
sudo install -D -m 644 "$SESSION_FILES_DIR/veyra-session.desktop" "$SESSION_ENTRY"
if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$SESSION_FILES_DIR/veyra-session.desktop"
fi

printf '\nZarejestrowano sesję Veyra Desktop.\n'
printf 'Wyloguj się i na ekranie logowania wybierz „Veyra Desktop”.\n'
printf 'Zwykła sesja XFCE pozostaje dostępna jako bezpieczny powrót.\n'
