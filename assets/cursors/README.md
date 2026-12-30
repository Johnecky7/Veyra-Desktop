# Veyra Xcursor artwork and compiled themes

These 64 × 64 SVGs are the source artwork for the `Veyra-Obsidian` (dark) and `Veyra-Pearl` (light) Xcursor themes. The visual direction is a clean, high-contrast Fedora/Adwaita-inspired pointer set; it is not a copy of Fedora's installed cursor files.

The `compiled/black` and `compiled/white` directories contain ready-to-install Xcursor binaries. Each file stores nominal image sizes 24, 32, 48 and 64 px. `cursorctl.py` validates these files and copies the selected color variant into `~/.icons/<theme>/cursors`; runtime installation does not invoke an SVG renderer or an Xcursor compiler.

The artwork is static. Do not add pointer trails, cursor tails, animated echoes or fullscreen pointer overlays. When changing SVG artwork or hotspot values, run `python3 tools/build_cursors.py` (build-time dependencies: `cairosvg` and `Pillow`), then increment `THEME_REVISION` in `cursorctl.py`; the updater will rebuild the selected installed theme without resetting user settings.
