#!/usr/bin/env bash
set -Eeuo pipefail

REPO="Johnecky7/Veyra-Desktop"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(tr -d '\r\n' < "$SOURCE_DIR/VERSION")"
TAG="v${VERSION}"
ASSET_NAME="veyra-shell-${VERSION}.zip"

fail() { printf '\nVeyra Release Publisher: %s\n' "$1" >&2; exit 1; }
info() { printf '\n==> %s\n' "$1"; }

[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "Nieprawidłowy numer VERSION: $VERSION"
[[ -f "$SOURCE_DIR/install.sh" && -f "$SOURCE_DIR/macdock.py" && -f "$SOURCE_DIR/updatectl.py" && -f "$SOURCE_DIR/veyra_wayland_shell.py" && -f "$SOURCE_DIR/veyra-wayland.desktop" && -x "$SOURCE_DIR/veyra-wayland-session" ]] || fail "Uruchom skrypt z pełnego pakietu Veyra Desktop Wayland."

for command_name in gh git python3; do
  command -v "$command_name" >/dev/null 2>&1 || fail "Brakuje programu $command_name."
done
gh auth status --hostname github.com >/dev/null 2>&1 || fail "Zaloguj GitHub CLI: gh auth login --hostname github.com --git-protocol https --web"
gh auth setup-git --hostname github.com >/dev/null 2>&1 || fail "Nie udało się skonfigurować uwierzytelniania Git."
gh repo view "$REPO" >/dev/null 2>&1 || fail "Konto GitHub nie ma dostępu do $REPO."

info "Sprawdzam pełne źródła Veyra Desktop $VERSION"
(
  cd "$SOURCE_DIR"
  python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py cursorfx.py tools/build_cursors.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
  bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh assets/veyra-wayland/autostart assets/veyra-desktop/register-session.sh assets/veyra-desktop/veyra-session assets/veyra-desktop/veyra-session-launcher
  python3 -c "import xml.etree.ElementTree as ET; ET.parse('assets/veyra-wayland/rc.xml'); ET.parse('assets/veyra-wayland/menu.xml')"
  if command -v desktop-file-validate >/dev/null 2>&1; then desktop-file-validate veyra-wayland.desktop; fi
  python3 tests/smoke_test.py
  test -f assets/veyra_widgets.py
  test -f assets/weather/snow.svg
  test -f assets/weather/rain.svg
) || fail "Walidacja projektu nie przeszła. Niczego nie wysłano na GitHub."

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/veyra-publish.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT
CLONE_DIR="$TMP_DIR/Veyra"

info "Pobieram $REPO"
gh repo clone "$REPO" "$CLONE_DIR" >/dev/null 2>&1 || fail "Nie udało się sklonować $REPO."
git -C "$CLONE_DIR" fetch origin main --tags >/dev/null 2>&1 || fail "Nie udało się pobrać main i tagów."
git -C "$CLONE_DIR" checkout -B main origin/main >/dev/null 2>&1 || fail "Nie udało się przełączyć na main."
if git -C "$CLONE_DIR" ls-remote --exit-code --tags origin "refs/tags/$TAG" >/dev/null 2>&1; then
  fail "Tag $TAG już istnieje. Nie nadpisuję istniejącego wydania."
fi

info "Przygotowuję pełne repozytorium (nie sam patch)"
python3 - "$SOURCE_DIR" "$CLONE_DIR" <<'PY'
import pathlib, shutil, sys
source = pathlib.Path(sys.argv[1]).resolve()
target = pathlib.Path(sys.argv[2]).resolve()
for item in target.iterdir():
    if item.name == '.git':
        continue
    if item.is_dir() and not item.is_symlink():
        shutil.rmtree(item)
    else:
        item.unlink()
for item in source.iterdir():
    if item.name in {'.git', '__pycache__', 'dist'}:
        continue
    if item.is_symlink():
        raise SystemExit(f'Symlink not allowed in source tree: {item.name}')
    dst = target / item.name
    if item.is_dir():
        shutil.copytree(item, dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.zip'))
    elif item.suffix not in {'.pyc', '.zip'}:
        shutil.copy2(item, dst)
PY

info "Waliduję dokładnie drzewo, które zostanie opublikowane"
(
  cd "$CLONE_DIR"
  python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py cursorfx.py tools/build_cursors.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
  bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh assets/veyra-wayland/autostart assets/veyra-desktop/register-session.sh assets/veyra-desktop/veyra-session assets/veyra-desktop/veyra-session-launcher
  python3 -c "import xml.etree.ElementTree as ET; ET.parse('assets/veyra-wayland/rc.xml'); ET.parse('assets/veyra-wayland/menu.xml')"
  if command -v desktop-file-validate >/dev/null 2>&1; then desktop-file-validate veyra-wayland.desktop; fi
  python3 tests/smoke_test.py
  test -f assets/veyra_widgets.py
  test -f assets/weather/snow.svg
  test -f assets/weather/rain.svg
) || fail "Walidacja drzewa repozytorium nie przeszła."

git -C "$CLONE_DIR" add -A
if ! git -C "$CLONE_DIR" diff --cached --quiet; then
  git -C "$CLONE_DIR" -c user.name='Veyra Release Publisher' -c user.email='veyra-release-publisher@users.noreply.github.com' commit -m "Publish Veyra Desktop $VERSION" >/dev/null
fi

info "Wysyłam pełne źródła na main"
git -C "$CLONE_DIR" push origin HEAD:main || fail "Nie udało się wysłać źródeł na main."
RELEASE_COMMIT="$(git -C "$CLONE_DIR" rev-parse HEAD)"

info "Tworzę tag $TAG"
git -C "$CLONE_DIR" -c user.name='Veyra Release Publisher' -c user.email='veyra-release-publisher@users.noreply.github.com' tag -a "$TAG" "$RELEASE_COMMIT" -m "Veyra Desktop $VERSION"
git -C "$CLONE_DIR" push origin "refs/tags/$TAG" || fail "Źródła są na main, ale tag $TAG nie został wysłany."

printf '\nTag %s został wysłany. GitHub Actions buduje ZIP %s.\n' "$TAG" "$ASSET_NAME"
printf 'Sprawdzam status automatycznej publikacji (bez interaktywnego gh run watch)...\n'
RUN_URL=""
for _ in $(seq 1 45); do
  RELEASE_ASSETS="$(gh api "repos/$REPO/releases/tags/$TAG" --jq '.assets[].name' 2>/dev/null || true)"
  if printf '%s\n' "$RELEASE_ASSETS" | grep -Fxq "$ASSET_NAME"; then
    printf '\nGotowe: Release %s zawiera %s.\n' "$TAG" "$ASSET_NAME"
    printf 'Otwórz: https://github.com/%s/releases/tag/%s\n' "$REPO" "$TAG"
    exit 0
  fi
  RUN_INFO="$(gh run list --repo "$REPO" --workflow publish-release.yml --branch "$TAG" --limit 1 --json status,conclusion,url --jq '.[0] // empty' 2>/dev/null || true)"
  if [[ -n "$RUN_INFO" ]]; then
    RUN_URL="$(printf '%s' "$RUN_INFO" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("url", ""))' 2>/dev/null || true)"
    STATUS="$(printf '%s' "$RUN_INFO" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("status", ""))' 2>/dev/null || true)"
    CONCLUSION="$(printf '%s' "$RUN_INFO" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("conclusion", ""))' 2>/dev/null || true)"
    if [[ "$STATUS" == "completed" && "$CONCLUSION" != "success" ]]; then
      fail "GitHub Actions zakończyło publikację błędem. Log: ${RUN_URL:-https://github.com/$REPO/actions}"
    fi
  fi
  sleep 2
done
printf '\nTag jest na GitHubie, ale asset nie pojawił się w czasie sprawdzania.\n'
printf 'Sprawdź workflow: %s\n' "${RUN_URL:-https://github.com/$REPO/actions}"
printf 'Nie wysyłaj tagu ponownie; poczekaj na zakończenie workflow i sprawdź Releases.\n'
