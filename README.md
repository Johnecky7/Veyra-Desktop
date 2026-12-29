# Veyra Desktop 0.12.3 — Xorg maintenance release

Veyra Desktop 0.12.3 is a maintenance update for the established Xorg/X11 shell. It focuses on stutter reduction, reliable menus and drag-and-drop, the weather and network panels, and full MPRIS music controls. It preserves the existing XFCE session services and does not change your login session or require a Wayland migration.

## Existing Xorg users — update through Veyra Update Center

If Veyra is already running in your Xorg session, do **not** run `install.sh` from this archive. That script belongs to the experimental 0.12.0 Wayland preview and registers a separate labwc session. Instead:

1. Download this complete release archive and extract it, or use the package's `publish-release.sh` only when publishing the release yourself.
2. Open **Veyra Update Center** from the top bar.
3. Choose **Aktualizuj** for Veyra Desktop 0.12.3.

The in-app updater validates the GitHub release ZIP, checks Python syntax, creates a per-user rollback backup, updates Veyra-owned files and restarts the current Xorg shell. It does not change XFCE settings or the display-manager session. Do not execute the downloaded `install.sh` for this Xorg maintenance update.

## What's fixed in 0.12.3

- **Game responsiveness:** Wnck work is coalesced, the dock no longer repeats the same matching scan once per launcher icon, and music metadata polling is paused while a fullscreen application is active. The shell uses the existing low-memory polling profile by default. These changes reduce Veyra's periodic work; game FPS and RAM use still depend on the machine, drivers and running applications and must be measured on the target system.
- **Weather:** enabled by default for a fresh install and migrated once on upgrade; IP geolocation tries multiple providers and caches valid coordinates for seven days. The floating weather card uses condition-specific SVG icons and can be changed to inline or hidden from its right-click menu. IP location is approximate, not GPS.
- **Network diagnostics:** lists active local IPv4/IPv6 addresses, default gateways and a validated public IP address. Public-IP lookup runs asynchronously and supports copying addresses.
- **Dock and task cards:** native GTK drag-and-drop reorders pinned icons and top-bar cards. Task cards can also be dropped on a workspace chip to move their window, or onto the empty task strip to move the card to the end. Completed drags do not trigger accidental clicks.
- **Menus:** workspace, task-card and dock overflow actions use actual GTK menu buttons. Context menus are positioned using the pointer event that opened them.
- **Music:** dock widget shows title/artist, elapsed and total time, a seek slider, previous/play/pause/next, volume, shuffle and repeat options via MPRIS (`playerctl`).
- **Animation and appearance:** dock hover animation uses cached icon sizes; the launch animation retains its transparent, click-through 18 px icon. System light/dark preference detection and the desktop selection rectangle are improved.

## Requirements and supported session

- Ubuntu/Debian-family desktop with Xorg/X11 and XFCE services; the original Veyra Xorg shell uses GTK 3, PyGObject, Cairo, libwnck and XFCE utilities.
- `playerctl` is needed for music metadata and playback controls.
- Network access is needed for weather, IP geolocation/public-IP lookup and GitHub update checks.
- `XDG_SESSION_TYPE` must be `x11`. The regular XFCE session remains available as a fallback.

Veyra 0.12.3 does not claim to be a native Wayland shell. The labwc/GTK Layer Shell code from 0.12.0 is an experimental preview, has not achieved full feature parity, and is not the recommended session for this release. Bazzite, Fedora atomic desktops and distributions beyond the tested Ubuntu/Debian Xorg path are not certified by this maintenance build.

## Publishing a release (maintainers)

The public repository is [Johnecky7/Veyra-Desktop](https://github.com/Johnecky7/Veyra-Desktop). To publish a new version, increment `VERSION`, update `CHANGELOG.md`, run the validation scripts, authenticate with GitHub CLI (`gh auth login`) and run `./publish-release.sh`. The script validates the complete tree, pushes `main`, creates a matching version tag and waits for GitHub Actions to create the ZIP asset. Never make the older private `Johnecky7/Veyra` repository public as a shortcut; it has separate history and access controls.

## Local validation

```bash
python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py updatectl.py veyra_widgets.py veyra_wayland_shell.py tests/smoke_test.py
bash -n install.sh uninstall.sh diagnose.sh register-session.sh veyra-session veyra-session-launcher veyra-wayland-session publish-release.sh
python3 tests/smoke_test.py
```

A live Xorg session is still required to measure game frame pacing, memory use, actual weather-provider availability, and GTK drag-and-drop behavior with the installed window manager. Static tests do not replace those desktop tests.
