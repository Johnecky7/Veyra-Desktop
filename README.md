# Veyra Desktop 0.12.12 — Cursor stability and desktop performance (Xorg maintenance update)

Veyra Desktop 0.12.12 refines the Xorg desktop for smoother use with many open windows. It replaces the cursor-following launch animation with a dock-local icon pulse, reduces unnecessary workspace widget rebuilds, and improves the shake-to-locate detector and diagnostics. It retains the static Fedora/Adwaita-inspired cursors with no tail or pointer trail. The built-in **Veyra Obsidian** and **Veyra Pearl** themes use a clean, high-contrast visual style inspired by Fedora's Adwaita desktop cursors. The pointer set includes matching arrow, link hand, text, wait/progress, help, crosshair, move, resize and zoom states. The cursors are static: no pointer trail, cursor tail or fullscreen pointer overlay is added.

The previous cursor updater depended on optional `rsvg-convert` and `xcursorgen` tools being present on each computer; when either was missing, it skipped building the cursor themes. This release ships validated Xcursor binaries at 24, 32, 48 and 64 px and installs them in `~/.icons`, a documented default Xcursor theme path for Ubuntu, so users do not need build tools just to activate the cursor theme.

When **Powiększ kursor po szybkim potrząśnięciu** is enabled in Preferences, a quick back-and-forth pointer movement briefly enlarges the real Xcursor and then restores the selected size. This works in the supported X11/XFCE maintenance session; it does not draw an overlay or leave a trail. The helper is disabled automatically when the system cursor theme is selected or Veyra exits.

## Existing Xorg users — one-command update

Run this one command in a terminal inside the current Veyra/X11 session:

```bash
python3 ~/.local/share/macdock-glass/updatectl.py --update Johnecky7/Veyra-Desktop
```

It checks the latest stable release, downloads and validates the ZIP, compiles the Python files, creates a rollback backup, installs the update, and restarts Veyra. A confirmation dialog appears after restart; confirm the new session within 30 seconds or the updater automatically restores the previous version. Do not run it with `sudo`. It does not register a Wayland session or change XFCE settings.

Do **not** run `install.sh` from this archive for this Xorg maintenance update. The included root installer belongs to the experimental 0.12.0 Wayland preview and registers a separate labwc session.

## What's changed in 0.12.12

- Removed the floating launch-feedback window that followed the pointer and moved every 40 ms. Launch feedback is now a brief visual pulse on the relevant dock icon; it never moves, covers or intercepts the real pointer.
- Grouped workspace windows in one pass instead of scanning the complete window list for every workspace.
- Reuse the workspace switcher GTK widgets when window membership and workspace names are unchanged; an ordinary workspace switch now updates only the active state instead of destroying and rebuilding all buttons and mini-icons.
- Avoid redundant dock active-state GTK changes.
- Made shake-to-locate more tolerant of normal hand movement, added vertical shake detection, and reduced idle pointer polling to 12.5 Hz while sampling at 50 Hz during movement.
- Record shake-helper startup, detection and XSettings failures in `~/.cache/veyra-shell/cursorfx.log`.
- Made every dock icon cell and image allocation square. Hover now changes only the icon background, not its margins or dimensions, removing the tall/stretching effect and the 60 FPS hover timer.
- Hardened fullscreen handling with faster event-driven state checks, borderless fullscreen detection across monitors, recovery after repeated Wnck query failures, proper dock-animation cancellation and automatic cursor-theme reapplication after fullscreen exits.
- Added a one-command updater with archive validation, backup, automatic rollback watchdog and post-restart confirmation.

## What's changed in 0.12.11

- Installs themes in `~/.icons`, a documented default Xcursor theme location on Ubuntu.
- Ships ready-to-use multi-size Xcursor files; installing or updating a cursor theme no longer depends on local SVG renderer/compiler packages.
- Adds shake-to-locate: move the pointer quickly back and forth to enlarge it for a moment, with a timed return to the selected size.
- Adds a Preferences toggle for the effect. No pointer tail, trail, animation echo or fullscreen overlay is created.

## What's changed in 0.12.10

- Reworked both cursor themes with a consistent Adwaita/Fedora-inspired silhouette and mapped common Xcursor aliases to their matching pointer shapes.
- Removed the paw cursor and added automatic cursor-theme revision detection.
- Added a one-time migration that explicitly disables legacy pointer-trail settings.

## Previous maintenance notes

### 0.12.9 — Slightly lower dock content

The complete classic dock content row was lowered by 8 px inside the existing bottom-anchored dock window. Workspace controls, app icons, music and clock moved together; the dock remained flush with the screen edge. Width, window height, icon sizes, spacing, music layout and styling were unchanged.

### 0.12.8 — Wider classic dock

The existing Xorg dock was widened from a 680 px cap to 760 px. Its height, bottom anchoring, vertical spacing, icon sizes, visual style and music layout were kept unchanged. A one-time settings migration preserved existing preferences.

### 0.12.7 — Dock and stability maintenance

- **Dock:** retained the compact one-row music control, original item spacing and a 62 px scale baseline (about 55 px at the default scale).
- **Weather:** kept inline in the top bar and enabled by default; previous floating-card settings are migrated once.
- **Dock hover:** kept a single gentle upward icon lift that settles while hovered and resets on pointer leave.
- **Terminal:** made the VTE text area and window surface transparent using an RGBA visual.
- **Crash diagnostics:** writes Python thread stack traces on native fatal signals to `~/.cache/veyra-shell/fatal-crash.log`. This helps diagnose intermittent GTK/PyGObject/native-library crashes; it does not prevent a C-library segmentation fault.
- **Settings writes:** Veyra Forge and Veyra Wallpaper use unique temporary files, flush/fsync and atomic replacement when saving the shared settings document.
- **Lifecycle:** retained the fullscreen guard for Live Scene, asynchronous cursor application, launch animation and shutdown timer cleanup.

### Earlier Xorg improvements

- Reduced periodic UI work during games, consolidated window-list scans and paused media metadata polling while a fullscreen application is active.
- Fixed dock and task-card native drag lifecycle, menu activation, IP parsing and weather provider fallback.
- Added MPRIS playback controls, seek bar, times, previous/play/pause/next, volume, shuffle and repeat.
- Added light/dark theme detection and improved desktop rubberband selection.

## Requirements and supported session

- Ubuntu/Debian-family desktop with Xorg/X11 and XFCE services; the original Veyra Xorg shell uses GTK 3, PyGObject, Cairo, libwnck and XFCE utilities.
- `playerctl` is needed for music metadata and playback controls.
- Cursor themes use bundled Xcursor binaries; no cursor build tools are required on the user's machine. Maintainers can regenerate them with `python3 tools/build_cursors.py` after installing the optional build-time dependencies `cairosvg` and `Pillow`.
- Network access is needed for weather, IP geolocation/public-IP lookup and GitHub update checks.
- `XDG_SESSION_TYPE` must be `x11`. The regular XFCE session remains available as a fallback.

The labwc/GTK Layer Shell code from 0.12.0 is an experimental preview with incomplete feature parity and is not the recommended session for this maintenance release. Bazzite, Fedora atomic desktops and distributions beyond the tested Ubuntu/Debian Xorg path are not certified by this maintenance build. Fedora is a visual reference for the cursor artwork, not a claim of Fedora platform certification.

## Publishing a release (maintainers)

The public repository is [Johnecky7/Veyra-Desktop](https://github.com/Johnecky7/Veyra-Desktop). To publish a new version, increment `VERSION`, update `CHANGELOG.md`, run the validation scripts, authenticate with GitHub CLI (`gh auth login`) and run `./publish-release.sh`. The script validates the complete tree, pushes `main`, creates a matching version tag and waits for GitHub Actions to create the ZIP asset. Never make the older private `Johnecky7/Veyra` repository public as a shortcut.

## Local validation

```bash
python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py cursorfx.py tools/build_cursors.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh
python3 tests/smoke_test.py
```

A live Xorg session is required to measure game frame pacing, memory use, actual weather-provider availability, and GTK drag-and-drop behavior. Static tests do not replace those desktop tests.
