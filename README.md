# Veyra Desktop 0.12.10 — Cursor refresh (Xorg maintenance update)

Veyra Desktop 0.12.10 refreshes the built-in **Veyra Obsidian** and **Veyra Pearl** Xcursor themes with a clean, high-contrast visual style inspired by Fedora's Adwaita desktop cursors. The pointer set includes matching arrow, link hand, text, wait/progress, help, crosshair, move, resize and zoom states. The cursors are static: no pointer trail, cursor tail or fullscreen pointer overlay is added.

On the first shell start after updating, Veyra detects an older cursor-theme revision, rebuilds the selected per-user theme from the bundled SVG artwork and applies the theme selected in Preferences. The other cursor variant is built when selected. The rest of the user's settings are preserved. If `rsvg-convert` or `xcursorgen` is unavailable, Veyra keeps the existing cursor rather than installing an incomplete theme.

## Existing Xorg users — update through Veyra Update Center

Open **Veyra Update Center** from the top bar and choose **Aktualizuj** for Veyra Desktop 0.12.10. The in-app updater validates the GitHub release ZIP, checks Python syntax, creates a per-user rollback backup, updates Veyra-owned files and assets, and restarts the current Xorg shell. It does not register a Wayland session or change XFCE settings.

Do **not** run `install.sh` from this archive for this Xorg maintenance update. The included root installer belongs to the experimental 0.12.0 Wayland preview and registers a separate labwc session.

## What's changed in 0.12.10

- Reworked both cursor themes with a consistent Adwaita/Fedora-inspired silhouette: crisp high-contrast arrows, a readable link hand, text caret, wait/progress states, help, crosshair, move, resize and zoom cursors.
- Removed the paw cursor and mapped common Xcursor aliases to their matching pointer shapes.
- Added automatic cursor-theme revision detection and a one-time migration that explicitly disables legacy pointer-trail settings.
- Cursor artwork is rebuilt in a staging directory and only replaces the previous theme after a successful build.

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
- Cursor artwork compilation uses `rsvg-convert` and `xcursorgen`; missing optional tools do not block the rest of the shell.
- Network access is needed for weather, IP geolocation/public-IP lookup and GitHub update checks.
- `XDG_SESSION_TYPE` must be `x11`. The regular XFCE session remains available as a fallback.

The labwc/GTK Layer Shell code from 0.12.0 is an experimental preview with incomplete feature parity and is not the recommended session for this maintenance release. Bazzite, Fedora atomic desktops and distributions beyond the tested Ubuntu/Debian Xorg path are not certified by this maintenance build. Fedora is a visual reference for the cursor artwork, not a claim of Fedora platform certification.

## Publishing a release (maintainers)

The public repository is [Johnecky7/Veyra-Desktop](https://github.com/Johnecky7/Veyra-Desktop). To publish a new version, increment `VERSION`, update `CHANGELOG.md`, run the validation scripts, authenticate with GitHub CLI (`gh auth login`) and run `./publish-release.sh`. The script validates the complete tree, pushes `main`, creates a matching version tag and waits for GitHub Actions to create the ZIP asset. Never make the older private `Johnecky7/Veyra` repository public as a shortcut.

## Local validation

```bash
python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh
python3 tests/smoke_test.py
```

A live Xorg session is required to measure game frame pacing, memory use, actual weather-provider availability, and GTK drag-and-drop behavior. Static tests do not replace those desktop tests.
