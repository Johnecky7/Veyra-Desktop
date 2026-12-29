## 0.12.2 — Xorg launch-animation hotfix

- Reworked the X11 application-launch feedback as a genuinely transparent RGBA window with no visible EventBox or themed tile behind the icon.
- Reduced the application glyph to 18 px (below the default 24 px cursor), kept its original alpha channel, and positioned it close to the cursor hotspot.
- Shortened and softened the bounce; the feedback remains click-through and respects the existing reduced-motion and launch-animation preferences.
- Added regression checks for transparent styling, removal of the opaque EventBox, downscaling, compact dimensions and click-through behavior.

## 0.12.1 — Wayland shell startup hotfix

- Fixed the Wayland shell exiting after activation: top bar and dock are now `Gtk.ApplicationWindow` instances owned by the `Gtk.Application`, so GTK tracks their lifetime and keeps the shell main loop active.
- Removed GTK 3-incompatible CSS (`max-width`) and changed the unsupported `font-weight: 650` value to `600`.
- Removed a nonessential CSS letter-spacing declaration for broader GTK 3 compatibility.
- Corrected the Ubuntu/Debian notification daemon package name to `mako-notifier` (the executable remains `mako`).
- Added regression checks for application-owned layer windows and GTK 3-safe CSS.

## 0.12.0 — Wayland Preview

- Added a separate login session based on the standalone `labwc` Wayland compositor. The new Veyra shell is a GTK Layer Shell client and does not import X11/libwnck or call `xprop`.
- Added a native Wayland top bar and bottom dock with a GIO application launcher, clock, MPRIS controls through `playerctl`, colored Open-Meteo weather, and the GitHub Update Center.
- Added a Wayland session launcher and isolated labwc configuration under `~/.config/veyra/labwc`; the older XFCE/X11 implementation remains separate as a fallback in the source tree.
- Added package-manager installation paths for apt, dnf, pacman and zypper. `rpm-ostree`/Bazzite systems are detected and intentionally stopped until a dedicated RPM or image-based installer is available.
- The Wayland Update Center checks the public Releases channel and installs later stable updates in-app with validation, per-user backup and shell restart. This 0.12.0 migration is a prerelease and requires one manual installation because the older 0.11.0 updater cannot safely convert an X11 login session to Wayland.
- Preview limitations: not all old X11 features (including the full libwnck task list and its workspace UI) have been ported; broad compatibility with every distribution and display manager has not yet been proven in live testing.

## 0.11.0 — Optymalizacja, pogoda i multimedia

- Ograniczono częstotliwość odpytywania libwnck, fullscreen, krawędzi docka i kanału skrótów w trybie oszczędnym; zmniejszono rozmiar źródłowych ikon i dodano ograniczony cache pixbufów.
- Usunięto cykliczne odpytywanie czujników GPU z docka. W tym miejscu wyświetla się teraz tytuł aktualnie odtwarzanego utworu przez MPRIS/playerctl. Kliknięcie przełącza odtwarzanie, a menu kontekstowe daje poprzedni/następny utwór i odświeżenie.
- Dodano kolorową kartę pogody z osobnymi ikonami SVG dla słońca, chmur, deszczu, śniegu, mgły i burzy. Karta domyślnie lekko wysuwa się spod górnego paska; prawy klik pozwala przełączyć ją do paska albo ukryć.
- Zmniejszono odstępy między ikonami dolnego docka.
- Dodano krótką animację ikony aplikacji podążającej przy wskaźniku podczas uruchamiania. Okno animacji jest click-through; animację można wyłączyć w preferencjach, a ustawienie „Ogranicz animacje” ją respektuje.
- Przeniesiono domyślny kanał aktualizacji do publicznego repozytorium `Johnecky7/Veyra-Desktop`; istniejące ustawienia z prywatnego kanału są migrowane jednorazowo.

## 0.10.0 — Veyra Desktop: osobna sesja pulpitu

- Zmieniono główną nazwę środowiska w powiadomieniach i preferencjach na „Veyra Desktop”; nazwy wewnętrznych okien X11 pozostały stabilne dla menedżera okien.

- Veyra pojawia się jako osobna sesja „Veyra Desktop” na ekranie logowania obok standardowej sesji XFCE.
- Dodano wpis X11 dla GDM, LightDM i SDDM oraz bezpieczny launcher sprawdzający instalację dla bieżącego konta.
- Sesja używa sprawdzonych usług XFCE (xfce4-session, XFWM, xfdesktop i xfsettingsd); Veyra zastępuje natywny panel własnym górnym paskiem i dockiem. To osobna sesja logowania, nie nowy compositor ani niezależny window manager.
- Instalator doinstalowuje wymagane komponenty i rejestruje sesję systemowo. Zwykła sesja XFCE pozostaje dostępna do powrotu.
- Dodano `register-session.sh` do jednorazowej rejestracji sesji po aktualizacji z poziomu Update Center. Pliki sesji trafiają do zarządzanego katalogu `assets/`, który jest aktualizowany również przez starszy mechanizm 0.9.7.
- Przeniesiono poprawki z linii 0.9.8: kolejka ręcznego sprawdzania aktualizacji, ponawianie błędów sieciowych oraz przeciąganie kart z zachowaniem kolejności.
- Początkowa obsługa: Ubuntu/Debian i środowiska X11 z komponentami XFCE. Wayland nie jest jeszcze obsługiwany.

# Changelog

## 0.9.8 — Reliable Update Center and draggable task cards

- Fixed the Update Center race where a manual refresh clicked during an automatic background check was rejected as "already running". Manual requests now queue and run after the active request, including the full release history fetch.
- Improved GitHub API resilience with bounded retries for transient network/server failures, explicit authentication and permission messages, and rate-limit reset information.
- Fixed task-card ordering to use the order currently visible on the top bar instead of libwnck's independent window-list order.
- Made the full task strip an additional drop target: drag a card onto another card to place it before/after, or onto the free strip area to move it to the end.
- Preserved click-to-focus, threshold-based drag start, workspace drop targets, and persistent ordering.
- Added regression checks for task ordering, empty-strip drops, queued manual refreshes, and GitHub API retry/auth handling.

## 0.9.7 — Full GitHub Release for one-click updates

- Prepared the complete source package for publication as a GitHub Release ZIP asset, the format consumed by Veyra Update Center.
- Restored the complete Veyra source tree to the repository so subsequent tagged versions can be packaged by the standard release workflow.
- Preserved the Update Center flow: stable release checks, validated download, transactional install, backup and automatic rollback watchdog.

## 0.9.6 — Window cards visible across workspaces

- Fixed missing top-bar window cards on XFCE setups where applications were marked `SKIP_TASKLIST` or were opened on a different workspace than the currently active desktop.
- The task list now includes user-facing normal, dialog and utility windows from all workspaces. Veyra dock/top-bar windows remain excluded by window type.
- Cards from another workspace show a small `P2` / `P3` marker and a tooltip with the workspace number.
- Moving a window updates its card marker without needing a window close/reopen.
- An explicit empty-state label is shown when there are genuinely no user-facing application windows.
- Preserved threshold-based dragging, click activation, cross-workspace drop and persistent card ordering.

## 0.9.5 — Przeciąganie kart okien na górnym pasku
- Dodano przeciąganie kart otwartych okien na górnym pasku; zwykłe kliknięcie nadal aktywuje okno, bo przeciąganie rozpoczyna się dopiero po przekroczeniu progu ruchu myszy.
- Karty można upuszczać przed lub za inną kartą, aby trwale zmienić kolejność na górnym pasku.
- Kartę można przeciągnąć na numer pulpitu w przełączniku dolnego docka, aby przenieść okno na wybrany obszar roboczy i przełączyć widok na ten pulpit.
- Dodano podświetlenie celu upuszczenia i komunikat po przeniesieniu okna; obsłużono także okna przyklejone do wszystkich pulpitów.
- Kolejność kart zapisuje się w ustawieniach i pozostaje zachowana po ponownym uruchomieniu Veyra.

## 0.9.4 — Safer updates and clear release status
- Update Center now distinguishes an empty GitHub Releases catalog from an unsuccessful refresh. A missing release is shown as a normal empty state; network/access errors are shown separately and do not erase the last successfully loaded history.
- Automatic release checks now run every three minutes, with a manual refresh button and persistent top-bar update action.
- The Update Center no longer asks users to enter a repository address; it uses the built-in Veyra update channel.
- After installing an update, an independent 20-second watchdog protects the first launch. The new shell offers **Zachowaj aktualizację** and **Przywróć kopię zapasową**.
- If the updated shell does not start or is not confirmed before the countdown expires, the watchdog restores the previous application, bundled mods and icons, then attempts to restart the previous shell.
- User settings and pinned launchers remain outside the rollback set and are preserved.
- Added smoke tests for the no-release state, explicit confirmation and restoring the previous app/mod/icon trees.


## 0.9.3 — Update Center release history
- Added a manual update check that refreshes the GitHub release catalog directly from Veyra Update Center.
- Added expandable entries for each published release, with version, publication date, full release notes and a direct GitHub link.
- Clearly marks releases as available, installed or historical; the install action is enabled only for a newer stable release.
- Keeps six-hour background checks and the persistent top-bar update action; release history is fetched on demand to keep background checks lightweight.
- Improved Update Center layout with a scrollable release list and automatic catalog refresh when the panel opens.

## 0.9.2 — One-click GitHub updates
- Added six-hour GitHub Release checks with a desktop notification and a persistent top-bar “Aktualizuj” action.
- Added one-click download, ZIP path/type/size/CRC checks, project layout and Python syntax validation, transactional updates, timestamped rollback backups and automatic Veyra restart.
- Preserved user settings and pinned launchers during app/assets/icons/bundled-mod updates; the updater never runs downloaded `install.sh` or requires root.
- Added optional private repository access through an existing GitHub CLI login; OAuth tokens are read at runtime and never persisted by Veyra.
- Added a GitHub Actions workflow to package and publish complete, version-tagged Releases.
- Added updater install/backup tests and bumped the project version to 0.9.2.

## Dock & workspace interaction polish
- Replaced dock icon growth and minimize bounce with a steady-size highlight.
- Added midpoint-aware drag-and-drop ordering so icons can be placed before or after a target.
- Added visible `+` and `⋯` workspace controls; the ellipsis opens actions with a normal click.
- Added workspace deletion confirmation, window preservation while shifting workspace contents, and a hard one-workspace minimum.
- Added confirmation before removing a pinned application and corrected the bottom Control Center popover anchor so it opens above the dock.

## 0.9.1 — Clean Rebuild
- Removed the misleading opacity-only Wobble option and restored any XFWM opacity properties changed by earlier releases.
- Added EWMH/libwnck icon geometry hints so XFWM can target the matching dock icon when minimizing a window; retained a small dock spring feedback.
- Consolidated the top-right controls into one Control Center button and added a dedicated GitHub Update Center button.
- Added a public GitHub Releases checker with background checks, a visible update indicator, a safe ZIP downloader and no automatic execution of downloaded scripts.
- Added a compact, curated Veyra Forge catalog and hid legacy clock/cursor/opacity mods.
- Refined dock sizing, spacing and hover feedback.
- Updated the black/white Veyra cursor artwork.
- Added rounded styling for the native GTK desktop selection rectangle without a full-screen overlay.
- Added smoke tests for GitHub repository parsing and version comparison.


## 0.8.0 — Aurora & Desktop HUD

- Added original Veyra Aurora Light/Dawn/Night wallpaper artwork.
- Added Veyra Wallpaper for selecting photos and video frame sequences.
- Added low-power Ambient and video-sample Live Scene modes using XFCE wallpaper properties; sampled frames cover the clip and rotate at a low-power 2–12-second cadence; no fullscreen input overlays.
- Added GPU utilization meter to the dock with NVIDIA and DRM sysfs backends.
- Added Veyra Images viewer with fit, zoom and rotate.
- Added System/Light/Dark/Aurora palettes to Veyra Forge.
- Added spring pulse on matching dock icon after XFWM minimizes a window.
- Added migration to enable the requested weather/time and GPU HUD and reduce background polling.
- Updated app launchers, desktop entries, installer, uninstaller and diagnostics.

## 0.7.6 and earlier

See Git history and previous releases for earlier changes.
