#!/usr/bin/env python3
"""GitHub Releases checker and transactional Veyra updater.

Only an explicit user action installs an update. The updater validates the
archive, stages and compiles Python files, keeps a rollback backup, updates the
Veyra-owned application/assets/mods/icons, and never modifies user settings.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any


def _read_version() -> str:
    try:
        value = Path(__file__).with_name("VERSION").read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    return "0.9.2"


APP_VERSION = _read_version()
API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": f"Veyra-Shell/{APP_VERSION}",
    "X-GitHub-Api-Version": "2022-11-28",
}
MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
MAX_UNPACKED_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 10000
MANAGED_FILES = (
    "macdock.py", "panelctl.py", "shortcutctl.py", "cursorctl.py", "cursorfx.py",
    "pointerfxctl.py", "desktopctl.py", "wallpaperctl.py",
    "veyra_wallpaper.py", "veyra_images.py", "updatectl.py",
    "veyra_files.py", "veyra_terminal.py", "veyra_forge.py", "veyra_widgets.py",
    "veyra_wayland_shell.py", "VERSION",
)
APP_DIR = Path.home() / ".local" / "share" / "macdock-glass"
STATE_DIR = Path.home() / ".local" / "share" / "veyra-shell"
PENDING_UPDATE_FILE = STATE_DIR / "pending-update.json"
MOD_DIR = Path.home() / ".local" / "share" / "veyra-shell" / "mods"
ICON_DIR = Path.home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps"
REMOVED_MODS = (
    "pointer-motion-blur.json", "pointer-soft-trail.json", "no-pointer-telemetry.json",
    "dock-clock.json", "cursor-obsidian.json", "cursor-pearl.json",
    "motion-opacity.json", "resize-opacity.json", "window-wobble-lite.json",
    "example-soft-motion.json", "show-workspace-icons.json",
)
APP_ICONS = (
    "veyra-shell", "veyra-files", "veyra-terminal", "veyra-forge",
    "veyra-wallpaper", "veyra-images",
)

def _github_token() -> str | None:
    """Use the current gh CLI login for private repos; never persist its token."""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token and shutil.which("gh"):
        try:
            result = subprocess.run(
                ["gh", "auth", "token", "--hostname", "github.com"],
                capture_output=True, text=True, timeout=5, check=False,
            )
            if result.returncode == 0:
                token = result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            token = None
    return token.strip() if token and token.strip() else None


def _headers(accept: str | None = None) -> dict[str, str]:
    result = dict(API_HEADERS)
    if accept:
        result["Accept"] = accept
    token = _github_token()
    if token:
        result["Authorization"] = f"Bearer {token}"
    return result


def normalize_repo(value: str) -> tuple[str, str]:
    """Accept owner/name or a https://github.com/owner/name URL."""
    value = (value or "").strip()
    if not value:
        raise ValueError("Nie ustawiono repozytorium GitHub. Otwórz Preferencje → Aktualizacje.")
    if "://" in value:
        parsed = urllib.parse.urlparse(value)
        if parsed.scheme != "https" or parsed.netloc.lower() not in {"github.com", "www.github.com"}:
            raise ValueError("Obsługiwane są wyłącznie repozytoria https://github.com/…")
        value = parsed.path.strip("/")
    value = value.removesuffix(".git").strip("/")
    parts = value.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", part) for part in parts):
        raise ValueError("Nieprawidłowy adres. Użyj formatu właściciel/nazwa.")
    return parts[0], parts[1]


def version_key(value: str):
    """Return a dependency-free SemVer ordering key."""
    text = str(value or "").strip().lstrip("vV")
    match = re.fullmatch(
        r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?", text
    )
    if not match:
        raise ValueError(f"Nieobsługiwany numer wersji: {value!r}")
    major, minor, patch = (int(match.group(i)) for i in (1, 2, 3))
    prerelease = match.group(4)
    if prerelease is None:
        return major, minor, patch, 1, ()
    identifiers = []
    for part in prerelease.split("."):
        if not part:
            raise ValueError(f"Nieobsługiwany numer wersji: {value!r}")
        identifiers.append((0, int(part)) if part.isdigit() else (1, part.casefold()))
    return major, minor, patch, 0, tuple(identifiers)


def _request_json_payload(url: str) -> Any:
    """Fetch bounded GitHub JSON with transient retries and actionable private-repo errors."""
    if not str(url).startswith("https://api.github.com/"):
        raise ValueError("Aktualizator może odpytywać wyłącznie bezpieczne GitHub API (HTTPS).")
    raw = None
    last_error = None
    for attempt in range(3):
        request = urllib.request.Request(url, headers=_headers())
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read(1_500_001)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (500, 502, 503, 504) and attempt < 2:
                time.sleep(0.4 * (attempt + 1))
                last_error = exc
                continue
            if exc.code == 401:
                raise RuntimeError(
                    "GitHub odrzucił token logowania. W terminalu wykonaj: gh auth refresh -h github.com -s repo"
                ) from exc
            if exc.code == 404:
                if _github_token():
                    raise LookupError(
                        "GitHub nie udostępnił repozytorium lub wydania temu tokenowi. Sprawdź, czy repozytorium Johnecky7/Veyra-Desktop i tag wydania są dostępne."
                    ) from exc
                raise LookupError(
                    "Nie znaleziono publicznego repozytorium lub wydania Veyra Desktop. Sprawdź kanał aktualizacji i połączenie z GitHubem."
                ) from exc
            if exc.code == 403:
                remaining = str(exc.headers.get("X-RateLimit-Remaining", "")) if exc.headers else ""
                if remaining == "0":
                    reset = str(exc.headers.get("X-RateLimit-Reset", "")) if exc.headers else ""
                    suffix = f" Reset limitu API: {reset}." if reset.isdigit() else ""
                    raise RuntimeError("GitHub ograniczył liczbę zapytań API." + suffix) from exc
                raise RuntimeError(
                    "GitHub odmówił dostępu (HTTP 403). Odśwież uprawnienia: gh auth refresh -h github.com -s repo"
                ) from exc
            raise RuntimeError(f"GitHub API zwróciło HTTP {exc.code}.") from exc
        except (OSError, TimeoutError) as exc:
            if attempt < 2:
                time.sleep(0.4 * (attempt + 1))
                last_error = exc
                continue
            raise RuntimeError(f"Nie można połączyć się z GitHubem po 3 próbach: {exc}") from exc
    if raw is None:
        raise RuntimeError(f"Nie udało się pobrać odpowiedzi GitHub API: {last_error}")
    if len(raw) > 1_500_000:
        raise RuntimeError("Odpowiedź GitHub API jest nieoczekiwanie duża.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("GitHub zwrócił nieprawidłowe dane JSON.") from exc


def _request_json(url: str) -> dict[str, Any]:
    result = _request_json_payload(url)
    if not isinstance(result, dict):
        raise RuntimeError("GitHub zwrócił nieoczekiwany format danych (oczekiwano obiektu JSON).")
    return result


def _request_json_list(url: str) -> list[dict[str, Any]]:
    result = _request_json_payload(url)
    if not isinstance(result, list) or any(not isinstance(item, dict) for item in result):
        raise RuntimeError("GitHub zwrócił nieoczekiwany format historii wydań.")
    return result


def _release_zip_assets(release: dict[str, Any]) -> list[dict[str, str]]:
    assets = release.get("assets") if isinstance(release.get("assets"), list) else []
    found = [
        {"name": str(asset.get("name", "")), "url": str(asset.get("url", ""))}
        for asset in assets
        if isinstance(asset, dict)
        and str(asset.get("name", "")).lower().endswith(".zip")
        and str(asset.get("url", "")).startswith("https://api.github.com/")
    ]
    found.sort(key=lambda item: (0 if "veyra" in item["name"].casefold() else 1, item["name"].casefold()))
    return found


def _build_release_catalog(repo: str, current_version: str, limit: int) -> dict[str, Any]:
    """Fetch one release list and build both the latest-update state and history."""
    owner, name = normalize_repo(repo)
    count = max(1, min(int(limit), 20))
    api_url = (
        f"https://api.github.com/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(name)}"
        f"/releases?per_page={count}"
    )
    raw_releases = _request_json_list(api_url)
    current_key = version_key(current_version)
    releases: list[dict[str, Any]] = []

    for release in raw_releases:
        if release.get("draft"):
            continue
        tag = str(release.get("tag_name") or "").strip()
        if not tag:
            continue
        try:
            release_key = version_key(tag)
        except ValueError:
            # Ignore GitHub releases that do not use Veyra's SemVer tags.
            continue
        is_prerelease = bool(release.get("prerelease")) or "-" in tag.lstrip("vV")
        releases.append({
            "latest_version": tag,
            "release_name": str(release.get("name") or tag),
            "published_at": str(release.get("published_at") or release.get("created_at") or ""),
            "html_url": str(release.get("html_url") or f"https://github.com/{owner}/{name}/releases"),
            "body": str(release.get("body") or "")[:12000],
            "prerelease": is_prerelease,
            "update_available": release_key > current_key and not is_prerelease,
            "assets": _release_zip_assets(release),
            "zipball_url": str(release.get("zipball_url") or ""),
            "_version_key": release_key,
        })

    releases.sort(key=lambda item: item["_version_key"], reverse=True)
    stable = [item for item in releases if not item["prerelease"]]
    latest = stable[0] if stable else None
    html_url = f"https://github.com/{owner}/{name}/releases"

    if latest is None:
        result = {
            "repository": f"{owner}/{name}",
            "current_version": current_version,
            "latest_version": "",
            "update_available": False,
            "no_releases": not bool(releases),
            "no_stable_releases": bool(releases),
            "html_url": html_url,
            "zipball_url": "",
            "assets": [],
            "published_at": "",
            "release_name": "Brak opublikowanych wydań",
            "body": "",
            "releases": [
                {key: value for key, value in item.items() if key not in {"_version_key", "zipball_url"}}
                for item in releases[:count]
            ],
            "release_count": len(releases),
        }
        return result

    result = {
        "repository": f"{owner}/{name}",
        "current_version": current_version,
        "latest_version": latest["latest_version"],
        "update_available": bool(latest["_version_key"] > current_key),
        "no_releases": False,
        "no_stable_releases": False,
        "html_url": latest["html_url"],
        "zipball_url": latest["zipball_url"],
        "assets": latest["assets"],
        "published_at": latest["published_at"],
        "release_name": latest["release_name"],
        "body": latest["body"][:4000],
        "releases": [],
        "release_count": len(releases),
    }
    for item in releases[:count]:
        clean = dict(item)
        clean.pop("_version_key", None)
        clean.pop("zipball_url", None)
        result["releases"].append(clean)
    return result


def check_latest(repo: str, current_version: str = APP_VERSION) -> dict[str, Any]:
    """Check GitHub Releases. An empty release list is a valid 'no updates yet' result."""
    return _build_release_catalog(repo, current_version, limit=20)


def check_release_catalog(repo: str, current_version: str = APP_VERSION, limit: int = 12) -> dict[str, Any]:
    """Return the newest stable release and a version-sorted expandable release history."""
    return _build_release_catalog(repo, current_version, limit=limit)


def _verify_archive(archive: zipfile.ZipFile) -> None:
    """Check archive paths, file types and actual decompressed size before use."""
    infos = archive.infolist()
    if len(infos) > MAX_ARCHIVE_ENTRIES:
        raise RuntimeError("Archiwum zawiera zbyt wiele plików.")
    advertised_total = 0
    for info in infos:
        raw_name = info.filename.replace("\\", "/")
        relative = PurePosixPath(raw_name)
        if relative.is_absolute() or not relative.parts or any(part in ("", ".", "..") for part in relative.parts):
            raise RuntimeError(f"Niebezpieczna ścieżka w ZIP: {info.filename!r}")
        if ":" in relative.parts[0]:
            raise RuntimeError(f"Niebezpieczna ścieżka w ZIP: {info.filename!r}")
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise RuntimeError(f"Archiwum zawiera niedozwolone dowiązanie symboliczne: {info.filename}")
        advertised_total += 0 if info.is_dir() else info.file_size
        if advertised_total > MAX_UNPACKED_BYTES:
            raise RuntimeError("Rozpakowane archiwum przekracza limit 512 MB.")

    actual_total = 0
    for info in infos:
        if info.is_dir():
            continue
        try:
            with archive.open(info, "r") as stream:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    actual_total += len(chunk)
                    if actual_total > MAX_UNPACKED_BYTES:
                        raise RuntimeError("Archiwum po rozpakowaniu przekracza limit 512 MB.")
        except (zipfile.BadZipFile, RuntimeError):
            raise
        except Exception as exc:
            raise RuntimeError(f"Nie można zweryfikować pliku ZIP {info.filename}: {exc}") from exc


def download_release(info: dict[str, Any], destination: Path) -> Path:
    """Download and validate a GitHub Release ZIP with bounded retries."""
    assets = info.get("assets") if isinstance(info.get("assets"), list) else []
    candidates = [
        item for item in assets
        if isinstance(item, dict)
        and str(item.get("url", "")).startswith("https://api.github.com/")
    ]
    candidates.sort(key=lambda item: (
        0 if "veyra" in str(item.get("name", "")).casefold() else 1,
        str(item.get("name", "")).casefold(),
    ))
    url = candidates[0]["url"] if candidates else str(info.get("zipball_url") or "")
    if not (url.startswith("https://github.com/") or url.startswith("https://api.github.com/")):
        raise ValueError("Wydanie nie udostępnia bezpiecznego archiwum ZIP z GitHuba.")

    tag = re.sub(r"[^A-Za-z0-9._-]+", "-", str(info.get("latest_version") or "latest"))[:80]
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"veyra-shell-{tag}.zip"
    temp = target.with_suffix(".zip.part")
    retryable_statuses = {429, 500, 502, 503, 504}
    last_error: Exception | None = None

    try:
        for attempt in range(3):
            total = 0
            temp.unlink(missing_ok=True)
            request = urllib.request.Request(url, headers=_headers("application/octet-stream"))
            try:
                with urllib.request.urlopen(request, timeout=45) as response, temp.open("wb") as stream:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_DOWNLOAD_BYTES:
                            raise RuntimeError("Archiwum przekracza limit 256 MB.")
                        stream.write(chunk)
                if total < 100:
                    raise RuntimeError("Pobrane archiwum jest zbyt małe.")
                break
            except urllib.error.HTTPError as exc:
                temp.unlink(missing_ok=True)
                if exc.code in retryable_statuses and attempt < 2:
                    last_error = exc
                    time.sleep(0.5 * (attempt + 1))
                    continue
                if exc.code == 401:
                    raise RuntimeError(
                        "GitHub odrzucił token przy pobieraniu pliku wydania. "
                        "Wykonaj: gh auth refresh -h github.com -s repo"
                    ) from exc
                if exc.code == 403:
                    remaining = str(exc.headers.get("X-RateLimit-Remaining", "")) if exc.headers else ""
                    if remaining == "0":
                        raise RuntimeError("GitHub ograniczył liczbę pobrań API; spróbuj ponownie po resecie limitu.") from exc
                    raise RuntimeError(
                        "GitHub odmówił pobrania pliku. Odśwież uprawnienia: gh auth refresh -h github.com -s repo"
                    ) from exc
                if exc.code == 404:
                    raise RuntimeError(
                        "Plik wydania nie jest dostępny dla tego konta. Sprawdź dostęp do prywatnego repozytorium i asset ZIP."
                    ) from exc
                raise RuntimeError(f"GitHub nie pozwolił pobrać archiwum (HTTP {exc.code}).") from exc
            except (OSError, TimeoutError) as exc:
                temp.unlink(missing_ok=True)
                if attempt < 2:
                    last_error = exc
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"Nie udało się pobrać archiwum po 3 próbach: {exc}") from exc
        else:
            raise RuntimeError(f"Nie udało się pobrać archiwum: {last_error}")

        with zipfile.ZipFile(temp) as archive:
            _verify_archive(archive)
            names = [name.replace("\\", "/") for name in archive.namelist()]
            if not any(PurePosixPath(name).name == "install.sh" for name in names):
                raise RuntimeError("ZIP nie zawiera install.sh. Wydaj pełne archiwum źródłowe Veyra.")
            if not any(PurePosixPath(name).name == "VERSION" for name in names):
                raise RuntimeError("ZIP nie zawiera pliku VERSION.")
        temp.replace(target)
        return target
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def _locate_source_root(archive: zipfile.ZipFile, temporary: Path) -> Path:
    infos = archive.infolist()
    if len(infos) > MAX_ARCHIVE_ENTRIES:
        raise RuntimeError("Archiwum zawiera zbyt wiele plików.")
    total = 0
    safe_entries: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
    for info in infos:
        raw_name = info.filename.replace("\\", "/")
        relative = PurePosixPath(raw_name)
        if relative.is_absolute() or not relative.parts or any(part in ("", ".", "..") for part in relative.parts):
            raise RuntimeError(f"Niebezpieczna ścieżka w ZIP: {info.filename!r}")
        if ":" in relative.parts[0]:
            raise RuntimeError(f"Niebezpieczna ścieżka w ZIP: {info.filename!r}")
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise RuntimeError(f"Archiwum zawiera niedozwolone dowiązanie symboliczne: {info.filename}")
        if info.is_dir():
            continue
        total += info.file_size
        if total > MAX_UNPACKED_BYTES:
            raise RuntimeError("Rozpakowane archiwum przekracza limit 512 MB.")
        safe_entries.append((info, relative))

    roots = {relative.parts[0] for _, relative in safe_entries}
    if len(roots) != 1:
        raise RuntimeError("Archiwum powinno zawierać jeden katalog główny projektu Veyra.")
    root_name = next(iter(roots))
    root = temporary / root_name
    for info, relative in safe_entries:
        entry_mode = (info.external_attr >> 16) & 0xFFFF
        target = temporary.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Never overwrite through a symlink created by another archive entry.
        resolved_parent = target.parent.resolve()
        if not resolved_parent.is_relative_to(temporary.resolve()):
            raise RuntimeError("Archiwum próbuje zapisać plik poza katalogiem tymczasowym.")
        with archive.open(info, "r") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output, length=1024 * 1024)
        os.chmod(target, 0o755 if entry_mode & 0o111 else 0o644)
    required = ("install.sh", "VERSION", "macdock.py", "updatectl.py", "veyra_widgets.py", "assets", "mods")
    for name in required:
        if not (root / name).exists():
            raise RuntimeError(f"Archiwum nie zawiera wymaganego elementu: {name}")
    return root


def _copy_tree_contents(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, symlinks=False)


def install_release(archive_path: Path, expected_version: str = "", app_dir: Path = APP_DIR, *, start_watchdog: bool = False, confirmation_seconds: int = 20) -> dict[str, str]:
    """Install a validated source ZIP, back up managed data, and preserve settings."""
    archive_path = Path(archive_path).expanduser().resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(f"Nie znaleziono archiwum: {archive_path}")
    config_dir = Path.home() / ".config" / "macdock-glass"
    settings_file = config_dir / "settings.json"
    launchers_file = config_dir / "launchers.json"
    mods_dir = Path.home() / ".local" / "share" / "veyra-shell" / "mods"
    icon_dir = Path.home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps"
    app_dir = Path(app_dir).expanduser()
    backup_parent = Path.home() / ".local" / "share" / "veyra-shell" / "backups"
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise RuntimeError("Nie uruchamiaj aktualizatora jako root. Zaloguj się na zwykłe konto użytkownika.")
    backup_parent.mkdir(parents=True, exist_ok=True)
    for managed_root in (app_dir, mods_dir, icon_dir):
        if managed_root.is_symlink():
            raise RuntimeError(f"Odmowa aktualizacji: katalog zarządzany jest dowiązaniem symbolicznym: {managed_root}")

    with tempfile.TemporaryDirectory(prefix="veyra-update-verify-") as temp_name:
        temporary = Path(temp_name)
        try:
            with zipfile.ZipFile(archive_path, "r") as archive:
                _verify_archive(archive)
                source_root = _locate_source_root(archive, temporary)
        except zipfile.BadZipFile as exc:
            raise RuntimeError("Pobrany plik nie jest poprawnym ZIP-em.") from exc

        new_version = (source_root / "VERSION").read_text(encoding="utf-8").strip()
        version_key(new_version)
        if expected_version and version_key(new_version) != version_key(expected_version):
            raise RuntimeError(
                f"Numer wersji w ZIP ({new_version}) nie zgadza się z wydaniem GitHub ({expected_version})."
            )
        if (app_dir / "VERSION").is_file():
            old_version = (app_dir / "VERSION").read_text(encoding="utf-8").strip()
        else:
            old_version = APP_VERSION
        if version_key(new_version) <= version_key(old_version):
            raise RuntimeError(f"Wersja {new_version} nie jest nowsza od zainstalowanej {old_version}.")

        for filename in MANAGED_FILES:
            source = source_root / filename
            if not source.is_file():
                raise RuntimeError(f"Brakuje pliku wymaganej części Veyra: {filename}")
        if not (source_root / "assets").is_dir() or not (source_root / "mods").is_dir():
            raise RuntimeError("Archiwum nie zawiera pełnych zasobów i modułów Veyra.")
        if not (source_root / "assets" / "veyra_widgets.py").is_file():
            raise RuntimeError("Archiwum nie zawiera helperów pogody i multimediów Veyra.")
        # Compile all shipped Python files before touching the installed copy.
        compile_check = temporary / "compile-check"
        shutil.copytree(source_root, compile_check, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        import py_compile
        for source in compile_check.rglob("*.py"):
            py_compile.compile(str(source), doraise=True)

        stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{int(time.time() * 1000) % 1000:03d}"
        backup = backup_parent / f"veyra-{old_version}-before-{new_version}-{stamp}"
        backup.mkdir(mode=0o700)
        copied_backups: list[tuple[Path, Path]] = []
        updated_targets: list[Path] = []
        try:
            for label, live in (("application", app_dir), ("mods", mods_dir), ("icons", icon_dir)):
                if live.exists():
                    saved = backup / label
                    shutil.copytree(live, saved, symlinks=True)
                    copied_backups.append((live, saved))
            app_dir.parent.mkdir(parents=True, exist_ok=True)
            mods_dir.mkdir(parents=True, exist_ok=True)
            icon_dir.mkdir(parents=True, exist_ok=True)

            for filename in MANAGED_FILES:
                target = app_dir / filename
                if target.is_symlink():
                    raise RuntimeError(f"Odmowa nadpisania dowiązania symbolicznego: {target}")
                shutil.copy2(source_root / filename, target)
                if filename.endswith(".py"):
                    os.chmod(target, 0o755)
                updated_targets.append(target)

            # Replace the bundled assets as a unit so obsolete icons/files do not linger.
            if (app_dir / "assets").is_symlink():
                raise RuntimeError("Odmowa zastąpienia katalogu assets będącego dowiązaniem symbolicznym.")
            _copy_tree_contents(source_root / "assets", app_dir / "assets")
            updated_targets.append(app_dir / "assets")

            for old_name in REMOVED_MODS:
                old_mod = mods_dir / old_name
                if old_mod.is_symlink():
                    raise RuntimeError(f"Odmowa usunięcia dowiązania symbolicznego: {old_mod}")
                old_mod.unlink(missing_ok=True)
            for mod in (source_root / "mods").glob("*.json"):
                target_mod = mods_dir / mod.name
                if target_mod.is_symlink():
                    raise RuntimeError(f"Odmowa nadpisania dowiązania symbolicznego: {target_mod}")
                shutil.copy2(mod, target_mod)
                updated_targets.append(mods_dir / mod.name)

            for name in APP_ICONS:
                icon_source = source_root / "assets" / f"{name}.svg"
                icon_target = icon_dir / icon_source.name
                if icon_target.is_symlink():
                    raise RuntimeError(f"Odmowa nadpisania dowiązania symbolicznego: {icon_target}")
                if icon_source.is_file():
                    shutil.copy2(icon_source, icon_target)
                    updated_targets.append(icon_dir / icon_source.name)
            (icon_dir / "macdock-glass.svg").unlink(missing_ok=True)

            # Do not overwrite or reset settings.json / launchers.json.
            if settings_file.exists() and not settings_file.is_file():
                raise RuntimeError("Plik ustawień Veyra nie jest zwykłym plikiem.")
            if launchers_file.exists() and not launchers_file.is_file():
                raise RuntimeError("Plik przypiętych aplikacji Veyra nie jest zwykłym plikiem.")
        except Exception:
            # Restore every managed directory from the pre-update backup.
            for live, saved in reversed(copied_backups):
                if live.exists():
                    shutil.rmtree(live) if live.is_dir() else live.unlink()
                if saved.exists():
                    shutil.copytree(saved, live, symlinks=True)
            # Remove newly-created managed folders that had no pre-update version.
            for live in (app_dir, mods_dir, icon_dir):
                if live.exists() and not any(original == live for original, _ in copied_backups):
                    shutil.rmtree(live) if live.is_dir() else live.unlink()
            raise

    result = {"version": new_version, "previous_version": old_version, "backup": str(backup)}
    if start_watchdog:
        pending = {
            "version": new_version,
            "previous_version": old_version,
            "backup": str(backup),
            "created_at": time.time(),
            "deadline": time.time() + max(5, min(int(confirmation_seconds), 120)),
        }
        _write_pending_update(pending)
        try:
            _start_pending_watchdog()
        except Exception:
            # If no independent watchdog can protect the update, do not leave
            # an unconfirmed shell installed without a rollback path.
            rollback_pending_update(restart=False)
            raise
        result["confirmation_seconds"] = str(max(5, min(int(confirmation_seconds), 120)))
        result["pending_confirmation"] = str(PENDING_UPDATE_FILE)
    return result


def _write_pending_update(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if PENDING_UPDATE_FILE.is_symlink():
        raise RuntimeError("Plik potwierdzenia aktualizacji jest dowiązaniem symbolicznym.")
    temporary = PENDING_UPDATE_FILE.with_name(f".{PENDING_UPDATE_FILE.name}.{os.getpid()}.tmp")
    payload = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, PENDING_UPDATE_FILE)
    finally:
        temporary.unlink(missing_ok=True)


def read_pending_update() -> dict[str, Any] | None:
    """Return the pending post-update confirmation state, if one is active."""
    try:
        if PENDING_UPDATE_FILE.is_symlink() or not PENDING_UPDATE_FILE.is_file():
            return None
        state = json.loads(PENDING_UPDATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            return None
        backup = Path(str(state.get("backup") or "")).expanduser().resolve()
        backup_root = (STATE_DIR / "backups").resolve()
        if not backup.is_relative_to(backup_root) or not backup.is_dir():
            return None
        deadline = float(state.get("deadline") or 0)
        if deadline <= 0:
            return None
        state["backup"] = str(backup)
        state["deadline"] = deadline
        return state
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def confirm_pending_update() -> bool:
    """Keep the newly installed release and stop its rollback watchdog."""
    lock_path = PENDING_UPDATE_FILE.with_suffix(".rollback.lock")
    if lock_path.exists():
        return False
    state = read_pending_update()
    if state is None or float(state.get("deadline") or 0) <= time.time():
        return False
    try:
        PENDING_UPDATE_FILE.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.exists():
        shutil.rmtree(path)


def _restore_directory(saved: Path, live: Path) -> None:
    """Restore one managed directory via a same-filesystem staged rename."""
    if live.is_symlink():
        raise RuntimeError(f"Odmowa przywrócenia katalogu będącego dowiązaniem symbolicznym: {live}")
    live.parent.mkdir(parents=True, exist_ok=True)
    staged = live.with_name(f".{live.name}.restore-{os.getpid()}")
    displaced = live.with_name(f".{live.name}.failed-update-{os.getpid()}")
    _remove_path(staged)
    _remove_path(displaced)
    if saved.is_dir():
        shutil.copytree(saved, staged, symlinks=True)
    if live.exists():
        os.replace(live, displaced)
    try:
        if saved.is_dir():
            os.replace(staged, live)
    except Exception:
        if displaced.exists() and not live.exists():
            os.replace(displaced, live)
        raise
    _remove_path(displaced)


def _restart_shell_after_rollback() -> None:
    """Restart the shell that owns the current session after an automatic rollback."""
    wayland_session = (os.environ.get("XDG_SESSION_TYPE", "").casefold() == "wayland"
                       or bool(os.environ.get("WAYLAND_DISPLAY")))
    wayland_launcher = Path.home() / ".local" / "bin" / "veyra-wayland-shell"
    legacy_launcher = Path.home() / ".local" / "bin" / "veyra-shell"

    if wayland_session:
        if wayland_launcher.is_file():
            command = [str(wayland_launcher)]
        else:
            shell = APP_DIR / "veyra_wayland_shell.py"
            command = [sys.executable, str(shell)] if shell.is_file() else []
    elif legacy_launcher.is_file():
        try:
            subprocess.run([str(legacy_launcher), "--quit"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=3, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
        time.sleep(0.7)
        command = [str(legacy_launcher), "--background"]
    else:
        shell = APP_DIR / "macdock.py"
        command = [sys.executable, str(shell)] if shell.is_file() else []

    if command:
        try:
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
        except OSError:
            pass


def rollback_pending_update(*, restart: bool = True) -> dict[str, Any]:
    """Restore the pre-update Veyra code/assets/mods/icons from the safety copy."""
    state = read_pending_update()
    if state is None:
        raise RuntimeError("Nie ma aktywnej kopii oczekującej na potwierdzenie.")
    lock_path = PENDING_UPDATE_FILE.with_suffix(".rollback.lock")
    try:
        lock_fd = os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise RuntimeError("Przywracanie kopii zapasowej już trwa.") from exc
    try:
        os.close(lock_fd)
        backup = Path(state["backup"])
        backup_root = (STATE_DIR / "backups").resolve()
        if not backup.resolve().is_relative_to(backup_root):
            raise RuntimeError("Kopia zapasowa znajduje się poza katalogiem Veyra.")
        mappings = (
            ("icons", ICON_DIR),
            ("mods", MOD_DIR),
            ("application", APP_DIR),
        )
        for label, live in mappings:
            saved = backup / label
            if saved.exists():
                _restore_directory(saved, live)
            else:
                _remove_path(live)
        PENDING_UPDATE_FILE.unlink(missing_ok=True)
    finally:
        lock_path.unlink(missing_ok=True)
    result = {
        "rolled_back": True,
        "restored_version": str(state.get("previous_version") or "poprzednia"),
        "failed_version": str(state.get("version") or "nieznana"),
        "backup": str(state.get("backup") or ""),
    }
    if restart:
        _restart_shell_after_rollback()
    return result


def _start_pending_watchdog() -> None:
    log_dir = Path.home() / ".cache" / "veyra-shell"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "update-watchdog.log"
    with log_path.open("a", encoding="utf-8") as log_stream:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--watch-pending"],
            stdin=subprocess.DEVNULL, stdout=log_stream, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True,
        )


def watch_pending_update() -> int:
    """Independent 20-second watchdog; an unconfirmed or unbootable update rolls back."""
    while True:
        state = read_pending_update()
        if state is None:
            return 0
        remaining = float(state["deadline"]) - time.time()
        if remaining <= 0:
            try:
                rollback_pending_update(restart=True)
                return 0
            except Exception as exc:
                log_path = Path.home() / ".cache" / "veyra-shell" / "update-watchdog.log"
                try:
                    with log_path.open("a", encoding="utf-8") as stream:
                        stream.write(f"Rollback failed: {exc}\n")
                except OSError:
                    pass
                return 1
        time.sleep(min(0.25, max(0.05, remaining)))


def main() -> int:
    parser = argparse.ArgumentParser(description="Veyra Shell GitHub updater")
    parser.add_argument("--check", metavar="OWNER/REPO")
    parser.add_argument("--download", metavar="OWNER/REPO")
    parser.add_argument("--install", type=Path, metavar="ZIP", help="zainstaluj sprawdzone archiwum Veyra")
    parser.add_argument(
        "--update", nargs="?", const="Johnecky7/Veyra-Desktop", metavar="OWNER/REPO",
        help="sprawdź, pobierz, zweryfikuj, zainstaluj najnowsze wydanie, zabezpiecz kopią i uruchom Veyra ponownie",
    )
    parser.add_argument("--watch-pending", action="store_true", help="uruchom niezależny zegar potwierdzenia aktualizacji")
    parser.add_argument("--confirm-update", action="store_true", help="zachowaj nową wersję Veyra")
    parser.add_argument("--rollback-pending", action="store_true", help="przywróć kopię sprzed aktualizacji")
    parser.add_argument("--tag", default="")
    parser.add_argument("--output", type=Path, default=Path.home() / "Pobrane")
    args = parser.parse_args()
    try:
        if args.watch_pending:
            return watch_pending_update()
        if args.update:
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                raise RuntimeError("Nie uruchamiaj aktualizatora jako root. Zaloguj się na zwykłe konto użytkownika.")
            release = check_latest(args.update)
            if not release.get("update_available"):
                print(json.dumps({
                    "updated": False,
                    "current_version": APP_VERSION,
                    "latest_version": release.get("latest_version") or APP_VERSION,
                    "message": "Veyra Desktop jest już aktualny.",
                }, ensure_ascii=False))
                return 0
            archive = download_release(release, args.output)
            result = install_release(
                archive,
                expected_version=str(release["latest_version"]),
                start_watchdog=True,
                confirmation_seconds=30,
            )
            print(json.dumps({
                "updated": True,
                **result,
                "message": "Aktualizacja zainstalowana; ponownie uruchamiam Veyra. Potwierdź start nowej wersji w oknie Veyra.",
            }, ensure_ascii=False))
            _restart_shell_after_rollback()
            return 0
        if args.confirm_update:
            if not confirm_pending_update():
                raise RuntimeError("Nie ma aktywnej aktualizacji do potwierdzenia.")
            print("Aktualizacja zachowana.")
            return 0
        if args.rollback_pending:
            print(json.dumps(rollback_pending_update(restart=True), ensure_ascii=False))
            return 0
        if args.check:
            info = check_latest(args.check)
            print(json.dumps(info, ensure_ascii=False))
            return 0
        if args.download:
            info = check_latest(args.download)
            if args.tag and info["latest_version"] != args.tag:
                raise RuntimeError("Tag wydania zmienił się od ostatniego sprawdzenia. Sprawdź aktualizacje ponownie.")
            path = download_release(info, args.output)
            print(path)
            return 0
        if args.install:
            result = install_release(args.install, expected_version=args.tag)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        parser.print_help()
        return 2
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
