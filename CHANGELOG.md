## 0.12.12 — Cursor stability and desktop performance

- Removed the floating launch-feedback toplevel that tracked the pointer and was repositioned every 40 ms. Launch feedback now briefly highlights the matching dock icon without creating or moving an extra window.
- Grouped Wnck windows by workspace in one pass. Workspace switching reuses existing GTK workspace buttons and mini-icons when their membership is unchanged, rather than tearing down and rebuilding the complete widget tree.
- Avoided redundant dock icon active-state updates when the state has not changed.
- Improved shake-to-locate detection thresholds while retaining direction-change and movement-extent checks; vertical shakes are supported. Pointer polling is adaptive: 12.5 Hz while idle and 50 Hz during movement.
- Added a persistent diagnostic log for shake-to-locate at `~/.cache/veyra-shell/cursorfx.log`.
- Expanded smoke tests for shake directions, moderate movement, workspace grouping and the absence of a pointer-following launch window.
- Made the dock icon cell and artwork square, preserve source-image aspect ratios, and remove hover margins/geometry animation.
- Hardened fullscreen handling with event-driven state checks, borderless fullscreen detection on secondary monitors, recovery after repeated Wnck failures, animation cancellation and cursor-theme reapplication after fullscreen exits.
- Added one-command updating: download, verify, back up, install, restart, and automatically roll back unless the new session is confirmed.

## 0.12.11 — Cursor loading fix and shake-to-locate

- Veyra now installs themes in `~/.icons`, a documented default Xcursor theme location on Ubuntu.
- Removed runtime dependencies on `rsvg-convert` and `xcursorgen`. The release contains real, multi-size Xcursor binaries (24, 32, 48 and 64 px) for both Obsidian and Pearl, and validates each binary before installing the theme.
- Added shake-to-locate for X11/Xfce. A deliberate, fast back-and-forth pointer movement briefly enlarges the actual system cursor and then restores its configured size. It uses no fullscreen overlay, cursor trail or tail.
- Added a Preferences checkbox to enable or disable shake-to-locate. The helper is stopped cleanly when Veyra exits or the system cursor theme is selected.
- Replaced fake renderer-based smoke tests with checks for real Xcursor headers, sizes, installation paths, and shake-detection behavior. Added `tools/build_cursors.py` so maintainers can reproducibly rebuild the shipped binaries from the SVG artwork.

## 0.12.10 — Clean Fedora-inspired cursor refresh

- Reworked both Veyra cursor themes with a consistent Adwaita/Fedora-inspired silhouette: crisp high-contrast arrows, a readable link hand, text caret, busy/progress states, crosshair, move, resize and zoom cursors.
- Removed the paw cursor and mapped common Xcursor aliases to the correct pointer shapes. The artwork is static and contains no pointer trail or trailing decoration.
- Added a cursor-theme revision marker. On the first launch after this update, Veyra rebuilds the selected outdated per-user theme from the bundled SVGs. The other variant is rebuilt when selected; the user's other settings are preserved.
- Cursor theme replacement is staged before the existing theme is moved, so a failed rebuild does not discard the previously working cursor set.
- Added a one-time migration that explicitly disables legacy pointer-trail settings and regression coverage for artwork, theme rebuilds and cursor aliases.

## 0.12.9 — Slightly lower dock content

- Lowered the entire classic dock content row by reducing its inner bottom inset from 12 px to 4 px. This moves the workspace switcher, app icons, music controls and clock down together so the workspace controls sit closer to the bottom edge.
- Kept the dock window bottom-anchored, so its lower edge remains flush with the screen and no gap appears beneath it. Width, window height, icon sizes, spacing, music layout and styling are unchanged.
- Added a regression assertion for the lower content-row inset and unchanged bottom-edge geometry.

## 0.12.8 — Wider classic dock (horizontal only)

- Widened the existing Xorg dock from a 680 px cap to 760 px (about 12% wider on larger displays).
- Increased the default width ratio to 70% while allowing up to 78% on smaller displays.
- Kept the dock height, bottom anchoring, vertical spacing, icon sizes, visual style and music layout unchanged.
- Added a one-time settings migration so existing users receive the wider dock without losing other preferences.
- Updated regression tests to verify the two width calculations and unchanged dock-height formula.

## 0.12.7 — Higher anchored dock and settings-write hardening

- Raised the entire classic dock further: the dock surface remains flush with the bottom screen edge while the taller window grows upward; the content row receives a matching inner lift. Width, one-row music control, icon spacing and classic styling remain unchanged.
- Replaced fixed `.json.tmp` staging files in Veyra Forge and Veyra Wallpaper with unique same-directory temporary files, flush/fsync and atomic replacement. This prevents those companion apps from colliding while writing the shared settings file.
- Kept verified 0.12.6 fixes: Live Scene pauses while a fullscreen game is active, cursor theme changes run off the GTK main thread, launch feedback is a single subtle hop, and top-bar polling sources are removed during shutdown.
- Corrected stale regression assertions that still expected the pre-0.12.6 dock geometry; expanded checks for dock anchoring, settings writes, fullscreen wallpaper pause and timer cleanup.

## 0.12.6 — Subtle dock lift, edge-anchored

- Raised the complete compact dock by increasing its scaled height baseline from 43 px to 52 px. The dock window remains bottom-anchored to the monitor, so it grows upward without creating a gap beneath it or changing its width, icon spacing, music control layout, or theme.
- Added regression assertions for the new height and the unchanged bottom-edge positioning/auto-hide geometry.

## 0.12.5 — Classic dock restoration and transparent Veyra Terminal

- Restored the familiar compact 0.12.3 dock proportions: original one-row MPRIS controller, original item spacing, 39 px baseline dock height and 680 px maximum width. The oversized two-line music capsule and 60–70 px dock are removed.
- Kept weather inline in the top bar and retained the subtle single upward icon lift from 0.12.4.
- Added a one-time settings migration to return existing 0.12.4 users from the expanded 72% dock width to the original 60% layout without resetting other preferences.
- Made Veyra Terminal's VTE text area and window surface transparent using an RGBA visual and transparent VTE background. The title bar, notebook tabs and terminal canvas are transparent; only transient hover feedback is drawn on buttons.

## 0.12.4 — Xorg dock, weather and stability refinement

- Moved weather permanently into the top bar by default; the detached floating weather card is no longer shown. The right-click menu keeps refresh, settings and hide/show actions.
- Rebuilt the dock media controller as a wider two-line capsule with track title, artist/player, seek progress, elapsed/total time and separate previous/play/next controls.
- Increased the dock's vertical space and width, moved the entire content row upward, and adjusted icon hit targets so icons, workspaces and controls no longer sit too close to the lower screen edge.
- Replaced repeated dock-icon zoom pulses with a single gentle upward lift that settles and remains raised while hovered; the icon returns to its normal position on pointer leave.
- Added Python faulthandler crash diagnostics at `~/.cache/veyra-shell/fatal-crash.log` to capture thread stacks if a native GTK/GObject segmentation fault occurs. This improves diagnosis; it does not claim to prevent a C-library crash.
- Preserved existing Xorg session and user settings; no Wayland session registration or system compositor changes are performed by the Update Center.

## 0.12.3 — Xorg maintenance, performance and interaction fixes

- Reduced periodic UI work during games: the music metadata worker pauses while a fullscreen application is active, duplicate top-bar refreshes were removed, polling intervals are less aggressive in low-memory mode, and active-window matching scans the Wnck list only once per pass.
- Optimized dock hover animation by caching scaled pixbufs and using a short, lightweight spring animation with clearer bounce peaks.
- Fixed native drag lifecycle for dock icons and top-bar task cards. A completed drag no longer triggers an accidental click/launch; cards can be reordered, dropped at the end of the task strip, or dropped on a workspace to move the window there.
- Replaced fragile overflow actions with real GTK menu buttons for workspace options, task-card actions and dock tools. Right-click menus now use the actual pointer event instead of a freed/borrowed GTK event.
- Added a full MPRIS dock controller: current title/artist, live elapsed/total time, seek slider, previous/play/pause/next, volume, shuffle and repeat modes. The progress timer respects seeking, fullscreen games and widget visibility and is cleaned up on shutdown.
- Kept weather enabled by default, refreshed cached IP geolocation through three providers, validated coordinates, and retained Open-Meteo current-condition icons and floating/inline display modes.
- Added local IPv4/IPv6 interface addresses, default gateways and asynchronous public-IP diagnostics with validation and copy buttons.
- Improved light/dark theme preference detection and preserved the native XFCE desktop selection rectangle with a small rounded border instead of an oversized rounded shape.
- Added regression coverage for weather-provider parsing, MPRIS durations and seek formatting, local/public IP parsing, menu availability, drag handling and fullscreen polling behavior.

## 0.12.2 — Xorg launch-animation hotfix

- The application icon is drawn on a transparent RGBA toplevel without an opaque container, scaled to 18 px while preserving its alpha channel. The compact click-through animation remains near the pointer and respects reduced-motion settings.

## 0.12.1 — Wayland shell startup hotfix

- The top bar and dock are GTK application windows associated with the Veyra application, ensuring the application lifecycle is tied to visible layer-shell surfaces.
- GTK 3 stylesheet values are restricted to supported properties.

## 0.12.0 — Wayland Preview

- Added a separate labwc Wayland login session with GTK Layer Shell surfaces and an experimental shell/Update Center implementation.
- This remains a preview and does not have full Xorg feature parity. The existing Xorg shell remains the supported feature-complete path for this maintenance release.

## 0.11.0 — Optimization Update

- Added the MPRIS dock widget and improved background polling, weather geolocation fallback, light theme detection and application launch feedback.
