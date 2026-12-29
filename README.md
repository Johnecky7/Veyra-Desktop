# Veyra Desktop 0.12.4 — Xorg maintenance release

Veyra Desktop 0.12.4 refines the established Xorg/X11 shell. It keeps the existing XFCE session services and does not change the login session. This release focuses on making the dock easier to use, moving weather into the top bar, improving the music controller, and collecting diagnostics for intermittent native crashes.

## Existing Xorg users — update through Veyra Update Center

For an existing Xorg installation, open **Veyra Update Center** from the top bar and choose **Aktualizuj** for Veyra Desktop 0.12.4. The in-app updater validates the GitHub release ZIP, checks Python syntax, creates a per-user rollback backup, updates Veyra-owned files and restarts the current Xorg shell. It does not register a Wayland session or change XFCE settings.

Do **not** run `install.sh` from this archive for this Xorg maintenance update. The included root installer belongs to the experimental 0.12.0 Wayland preview and registers a separate labwc session.

## What's fixed in 0.12.4

- **Weather:** now appears inside the top bar, not as a detached floating card. Existing settings are migrated to inline mode once; weather starts enabled. Right-click the top-bar weather item to refresh, open settings or hide it.
- **Music:** rebuilt the dock player as a wider two-line capsule with title, artist/player, progress slider, elapsed/total time and separate previous/play-pause/next controls. Volume, shuffle and repeat remain available from its context menu.
- **Dock alignment:** the dock is taller, wider and bottom-anchored with more vertical breathing room. Its workspaces, icons, music capsule, tools and clock are shifted upward from the screen edge.
- **Dock hover:** replaced repeated zoom/bounce pulses with one subtle upward lift that settles and remains raised while the pointer stays over the icon. It resets on pointer leave.
- **Crash diagnostics:** Veyra now writes Python thread stack traces on native fatal signals to `~/.cache/veyra-shell/fatal-crash.log`. This helps identify intermittent crashes in GTK/PyGObject/native libraries; it is diagnostic and does not claim to prevent a C-library segmentation fault.

## Previous fixes in 0.12.3

- Reduced periodic UI work during games, consolidated window-list scans and paused media metadata polling while a fullscreen application is active.
- Fixed dock and task-card native drag lifecycle, menu activation, IP parsing and weather provider fallback.
- Added MPRIS playback controls, seek bar, times, previous/play/pause/next, volume, shuffle and repeat.
- Added light/dark theme detection and improved desktop rubberband selection.

## Requirements and supported session

- Ubuntu/Debian-family desktop with Xorg/X11 and XFCE services; the original Veyra Xorg shell uses GTK 3, PyGObject, Cairo, libwnck and XFCE utilities.
- `playerctl` is needed for music metadata and playback controls.
- Network access is needed for weather, IP geolocation/public-IP lookup and GitHub update checks.
- `XDG_SESSION_TYPE` must be `x11`. The regular XFCE session remains available as a fallback.

Veyra 0.12.4 is the Xorg maintenance channel. The labwc/GTK Layer Shell code from 0.12.0 is an experimental preview with incomplete feature parity and is not the recommended session for this release. Bazzite, Fedora atomic desktops and distributions beyond the tested Ubuntu/Debian Xorg path are not certified by this maintenance build.

## Publishing a release (maintainers)

The public repository is [Johnecky7/Veyra-Desktop](https://github.com/Johnecky7/Veyra-Desktop). To publish a new version, increment `VERSION`, update `CHANGELOG.md`, run the validation scripts, authenticate with GitHub CLI (`gh auth login`) and run `./publish-release.sh`. The script validates the complete tree, pushes `main`, creates a matching version tag and waits for GitHub Actions to create the ZIP asset. Never make the older private `Johnecky7/Veyra` repository public as a shortcut.

## Local validation

```bash
python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh
python3 tests/smoke_test.py
```

A live Xorg session is required to measure game frame pacing, memory use, actual weather-provider availability, and GTK drag-and-drop behavior. Static tests do not replace those desktop tests.
