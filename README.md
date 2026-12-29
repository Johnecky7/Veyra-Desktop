# Veyra Desktop 0.12.2 — Xorg launch-animation hotfix and Wayland maintenance

Veyra Desktop 0.12.2 is a maintenance release. It fixes the Xorg application-launch animation so the app icon appears by itself on a transparent surface, at 18 px (smaller than the usual 24 px cursor), with click-through input and a shorter bounce. It also retains the 0.12.1 Wayland startup lifecycle fix. It starts the standalone `labwc` Wayland compositor and runs the Veyra top bar and dock as GTK Layer Shell surfaces. The new shell process does not import X11, `libwnck` or call `xprop`; it uses the Wayland display created by the compositor. The legacy XFCE/X11 implementation is retained in the source tree as a separate fallback, but the 0.12.0 installer registers the Wayland session.

This is a **preview**, not a claim of full parity with every desktop environment. The current Wayland shell provides the top bar, application launcher, compact dock, clock, MPRIS music controls, Open-Meteo weather card and GitHub Update Center. The older X11 build has more window-list, workspace and settings integrations; those features are not all ported to the Wayland shell yet.

## Existing Xorg users — apply this hotfix through Update Center

If you are already running Veyra on an Xorg/X11 session, do not run `install.sh` for this animation fix and do not switch login sessions. Publish the release from the package with `./publish-release.sh`, then open Veyra Update Center in the existing Xorg session and install **0.12.2** using the **Aktualizuj** action. The transactional updater replaces Veyra-owned user files and restarts the existing Xorg shell; it does not register or switch the login session. The standalone installer in this package remains the Wayland Preview installer.

## Supported installation targets

The installer has package-manager paths for:

- Ubuntu and Debian-family systems using `apt` (the distribution must provide `labwc` and GTK Layer Shell introspection packages).
- Fedora Workstation and other conventional Fedora installs using `dnf`.
- Arch Linux and Arch-derived distributions such as CachyOS using `pacman`.
- openSUSE Tumbleweed systems using `zypper` (package availability can differ on Leap/SLE).

The initial installer deliberately stops on Bazzite, Fedora Silverblue/Kinoite and other `rpm-ostree`-based atomic systems. Their system image and `/usr` layout are managed differently; layering the compositor and a login-session package should be delivered as a tested RPM or custom image, not improvised by a generic shell installer. Bazzite documents package layering as a last resort and notes that it creates a new deployment and requires reboot. See the [Bazzite package-layering guidance](https://docs.bazzite.gg/Installing_and_Managing_Software/rpm-ostree/).

NixOS, Gentoo, Alpine and other distributions without one of the listed package managers are not automatically supported in this preview. Their package names, Python GI typelib packaging, login-manager paths and service integration need separate packaging and tests.

## Install

Download the complete ZIP asset from the [Veyra Desktop 0.12.1 release](https://github.com/Johnecky7/Veyra-Desktop/releases/tag/v0.12.2), extract it, and run the installer as your normal user from a regular graphical desktop session:

```bash
cd ~/Pobrane
unzip -o veyra-shell-0.12.2.zip
cd veyra-shell-0.12.2
chmod +x install.sh
./install.sh
```

Do **not** run `sudo ./install.sh`. The script asks for administrator authentication only when it installs distribution packages and writes the system-wide Wayland session entry. It installs `labwc`, `swaybg`, `wofi`, `mako` (Ubuntu/Debian package: `mako-notifier`), `alacritty`, GTK 3, PyGObject, GTK Layer Shell, `playerctl` and the desktop portal packages through the detected package manager.

After installation, log out. At the display-manager screen select **Veyra Desktop (Wayland)**. Your previous Ubuntu/XFCE session is not removed and remains available as a fallback. The installer does not require the user to log into X11 to run Veyra; the new shell explicitly selects the GTK Wayland backend and starts `labwc` with its own configuration under `~/.config/veyra/labwc`.

## Desktop controls

- `Super+D` opens the application launcher (`wofi`).
- `Super+E` opens the home folder.
- `Super+1` through `Super+4` switch labwc workspaces.
- `Super+Q` closes the active window.
- The dock launches common browser, file manager, terminal, settings and software-center applications when installed.
- The music control uses MPRIS through `playerctl`.
- Right-click the weather control to set a city, refresh the forecast or hide the weather item.

## In-app updates

The Veyra Wayland shell checks the public GitHub Releases channel (`Johnecky7/Veyra-Desktop`) shortly after startup and then periodically. When a stable update is available, the top bar changes to **Aktualizuj · version** and Veyra sends a desktop notification. Open the Update Center and confirm the update. Veyra downloads the ZIP in the background, validates its paths and version, compiles staged Python modules, creates a rollback backup, updates the application files and restarts the Wayland shell. You do not need to manually download a ZIP for later updates.

**One-time migration note:** the 0.11.0 updater belongs to the old X11 implementation and cannot safely turn that installation into a Wayland login session just by replacing Python files. Therefore 0.12.0 is published as a GitHub prerelease and is intentionally not offered as a normal automatic update to 0.11.0. Install the Wayland migration package once using the steps above. Stable 0.12.x patch releases are delivered through the in-app Update Center.

The updater only replaces Veyra-owned user files. It does not silently run an installer as root or change the compositor, system packages or login-manager files during an ordinary shell update. A future packaging update that changes system dependencies will need an explicit installer step.

## Architecture and limitations

- Compositor: `labwc`, a standalone wlroots-based Wayland compositor. It handles windows, output and input; Veyra provides the desktop shell UI.
- Panels and dock: GTK 3 + GTK Layer Shell (`zwlr_layer_shell_v1`) on compatible Wayland compositors.
- Applications: freedesktop `.desktop` entries via GIO; they may use native Wayland or XWayland if the system has XWayland separately installed. The Veyra shell itself runs with `GDK_BACKEND=wayland` and does not require X11.
- Notifications: `mako` (Ubuntu/Debian package: `mako-notifier`).
- Wallpaper: `swaybg`.
- Updates: GitHub Releases, transactional per-user replacement with rollback backup.

This is a Wayland desktop session built around an existing compositor, not a new compositor written by Veyra. The layer-shell panel requires a compositor that supports the `zwlr_layer_shell_v1` protocol. GTK Layer Shell lists wlroots-based compositors as supported and GNOME-on-Wayland / X11 as unsupported; Veyra's provided session uses labwc. See the [labwc manual](https://labwc.github.io/labwc.1.html) and [GTK Layer Shell compatibility notes](https://github.com/wmww/gtk-layer-shell).

## Diagnostics and removal

Run `./diagnose.sh` from the extracted release folder to check the session, compositor, Python GTK bindings and memory snapshot. To remove Veyra's login entry and per-user shell files, run `./uninstall.sh` as your normal user; it asks for administrator authentication to remove the system-wide session entries. Your user settings in `~/.config/macdock-glass` are kept. Log out of the Veyra session before removing it.

## Public source and release channel

Source and releases: [Johnecky7/Veyra-Desktop](https://github.com/Johnecky7/Veyra-Desktop). The earlier private `Johnecky7/Veyra` repository is not made public by this project.


## 0.12.2 Xorg launch animation

The application icon is drawn on a transparent RGBA toplevel without an opaque container, scaled to 18 px while preserving its alpha channel. The compact click-through animation remains near the pointer and respects reduced-motion settings.

## 0.12.1 startup fix

The top bar and dock are GTK application windows associated with the Veyra application, ensuring the application lifecycle is tied to visible layer-shell surfaces. GTK 3 stylesheet values are restricted to supported properties.
