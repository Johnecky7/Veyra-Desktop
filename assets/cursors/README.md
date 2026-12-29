# Veyra Xcursor artwork

These 64 × 64 SVGs are the source artwork for the `Veyra-Obsidian` (dark) and `Veyra-Pearl` (light) Xcursor themes. The visual direction is a clean, high-contrast Fedora/Adwaita-inspired pointer set; it is not a copy of Fedora's installed cursor files.

`cursorctl.py` renders the selected color variant with `rsvg-convert` and generates the Xcursor files with `xcursorgen`. The `DEFS` table in `cursorctl.py` maps standard Xcursor names and aliases to these shapes and their hotspots.

The artwork is static. Do not add pointer trails, cursor tails, animated echoes or fullscreen pointer overlays. When changing the SVG set or cursor alias mapping, increment `THEME_REVISION` in `cursorctl.py`; the updater uses that marker to rebuild the selected installed theme without resetting user settings.
