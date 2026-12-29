## 0.12.9

The classic Xorg dock content is lowered slightly within the same bottom-anchored dock window. The workspace switcher sits closer to the screen edge; width, window height and styling are unchanged.

# Veyra Desktop 0.12.9 — Xorg maintenance release

## 0.12.7 dock adjustment

The full compact dock is raised further as one unit. At the default scale, the dock surface is about 55 px tall; its bottom edge remains anchored flush to the screen edge, so the extra height grows upward. The content row is also raised inside the dock. Width, spacing, classic one-row music controls and styling are unchanged.

Veyra Desktop 0.12.9 refines the established Xorg/X11 shell. It keeps the existing XFCE session services and does not change the login session. This release restores the compact Xorg dock design, keeps weather in the top bar, and makes Veyra Terminal transparent while retaining the subtle icon lift and crash diagnostics.

## What's changed in 0.12.9

- Lowered all dock contents by 8 px inside the existing bottom-anchored dock window. Workspace controls, icons, music and clock move together; the dock itself remains flush with the monitor edge. No width, height, icon-size or style changes.

## Existing Xorg users — update through Veyra Update Center

For an existing Xorg installation, open **Veyra Update Center** from the top bar and choose **Aktualizuj** for Veyra Desktop 0.12.9. The in-app updater validates the GitHub release ZIP, checks Python syntax, creates a per-user rollback backup, updates Veyra-owned files and restarts the current Xorg shell. It does not register a Wayland session or change XFCE settings.

Do **not** run `install.sh` from this archive for this Xorg maintenance update. The included root installer belongs to the experimental 0.12.0 Wayland preview and registers a separate labwc session.

## What's fixed in 0.12.7

- **Dock:** keeps the familiar compact 0.12.3 design, including the original one-row music control, original item spacing, a 62 px scale baseline (about 55 px at the default scale) and a 680 px maximum width. The oversized two-line player and expanded 60–70 px dock from 0.12.4 are removed.
- **Weather:** remains inside the top bar and is enabled by default. Existing floating-card settings are migrated to inline mode once.
- **Dock hover:** keeps the single gentle upward icon lift from 0.12.4; it settles and remains raised while the pointer stays over the icon, then resets on pointer leave.
- **Vertical alignment:** compared with 0.12.6, the dock grows about 9 px upward at the default scale while remaining flush with the bottom screen edge; the complete content row is lifted within it. Width and icon spacing are unchanged.
- **Veyra Terminal:** the terminal canvas is transparent and uses the compositor's RGBA visual. The compact title/control strip remains lightly translucent; there is no opaque background behind terminal text.
- **Crash diagnostics:** Veyra writes Python thread stack traces on native fatal signals to `~/.cache/veyra-shell/fatal-crash.log`. This helps identify intermittent GTK/PyGObject/native-library crashes; it is diagnostic and does not claim to prevent a C-library segmentation fault.

## Previous fixes in 0.12.3

- Reduced periodic UI work during games, consolidated window-list scans and paused media metadata polling while a fullscreen application is active.
- Fixed dock and task-card native drag lifecycle, menu activation, IP parsing and weather provider fallback.
- Added MPRIS playback controls, seek bar, times, previous/play/pause/next, volume, shuffle and repeat.
- Added light/dark theme detection and improved desktop rubberband selection.

## Additional maintenance in 0.12.7

- Veyra Forge and Veyra Wallpaper use unique temporary files and atomic replacement when saving the shared settings document; this avoids collisions on the former fixed `.json.tmp` file.
- The fullscreen guard for Live Scene, asynchronous cursor application, launch animation and shutdown timer cleanup remain in place and are covered by regression checks.
- A stale assertion in the 0.12.6 smoke test still expected the old dock dimensions even though the shipped source had already changed. The 0.12.7 test now checks the actual geometry and the edge-anchored position.

## Requirements and supported session

- Ubuntu/Debian-family desktop with Xorg/X11 and XFCE services; the original Veyra Xorg shell uses GTK 3, PyGObject, Cairo, libwnck and XFCE utilities.
- `playerctl` is needed for music metadata and playback controls.
- Network access is needed for weather, IP geolocation/public-IP lookup and GitHub update checks.
- `XDG_SESSION_TYPE` must be `x11`. The regular XFCE session remains available as a fallback.

Veyra 0.12.7 is the Xorg maintenance channel. The labwc/GTK Layer Shell code from 0.12.0 is an experimental preview with incomplete feature parity and is not the recommended session for this release. Bazzite, Fedora atomic desktops and distributions beyond the tested Ubuntu/Debian Xorg path are not certified by this maintenance build.

## Publishing a release (maintainers)

The public repository is [Johnecky7/Veyra-Desktop](https://github.com/Johnecky7/Veyra-Desktop). To publish a new version, increment `VERSION`, update `CHANGELOG.md`, run the validation scripts, authenticate with GitHub CLI (`gh auth login`) and run `./publish-release.sh`. The script validates the complete tree, pushes `main`, creates a matching version tag and waits for GitHub Actions to create the ZIP asset. Never make the older private `Johnecky7/Veyra` repository public as a shortcut.

## Local validation

```bash
python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh
python3 tests/smoke_test.py
```

A live Xorg session is required to measure game frame pacing, memory use, actual weather-provider availability, and GTK drag-and-drop behavior. Static tests do not replace those desktop tests.
