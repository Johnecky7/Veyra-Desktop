# Contributing

Thanks for helping improve Veyra Shell!

## Before opening an issue

1. Run `./diagnose.sh` in the same X11 session where Veyra Shell fails.
2. Include your Ubuntu/Xubuntu version, XFCE version, `XDG_SESSION_TYPE`, GPU vendor/driver and whether audio uses PipeWire or PulseAudio.
3. Include terminal output, but remove usernames, private paths, IP addresses and other personal information.

## Development

- The Wayland preview uses Python 3, GTK 3, PyGObject, Cairo and GTK Layer Shell; the legacy X11 shell also uses libwnck.
- Keep Wayland, X11 compatibility and display-manager integration isolated and document them.
- Test the Wayland shell under labwc; GTK Layer Shell requires a compositor implementing `zwlr_layer_shell_v1`.
- Do not use fullscreen transparent input windows for decoration; XFCE desktop clicks, selection, context menus and drag & drop must remain available.
- Avoid blocking subprocess calls in UI callbacks. Use short timeouts for queries and detached launches for GUI programs.
- Keep animations lightweight, cancellable and disabled by reduced-motion preference.
- Wallpaper integration must change XFCE xfconf properties rather than placing an interactive overlay over the desktop.
- Preserve the panel and wallpaper backup/restore behavior. Never delete or overwrite a user's XFCE configuration.
- Veyra Forge extensions must remain declarative JSON and may only touch allow-listed settings; never execute arbitrary extension code or run as root.

## Validation

Run the complete static checks before submitting changes:

```bash
python3 -m py_compile macdock.py panelctl.py shortcutctl.py cursorctl.py cursorfx.py tools/build_cursors.py pointerfxctl.py desktopctl.py wallpaperctl.py veyra_files.py veyra_terminal.py veyra_forge.py veyra_wallpaper.py veyra_images.py tests/smoke_test.py
bash -n install.sh uninstall.sh diagnose.sh
python3 tests/smoke_test.py
```

A real XFCE/X11 session is required for final testing of desktop stacking, compositor effects, GPU sensors and wallpaper behavior.
