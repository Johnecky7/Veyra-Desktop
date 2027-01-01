#!/usr/bin/env python3
"""Static release checks; does not import GTK or require a running X11 session."""
from __future__ import annotations
import ast, importlib.util, io, json, os, re, shutil, socket, subprocess, sys, tempfile, threading, time, typing, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PY_FILES = [
    'macdock.py', 'panelctl.py', 'shortcutctl.py', 'cursorctl.py', 'cursorfx.py', 'pointerfxctl.py',
    'desktopctl.py', 'wallpaperctl.py', 'veyra_files.py', 'veyra_terminal.py',
    'veyra_forge.py', 'veyra_wallpaper.py', 'veyra_images.py', 'veyra_widgets.py', 'veyra_wayland_shell.py', 'updatectl.py', 'tests/smoke_test.py'
]

def require(text: str, fragment: str, label: str):
    if fragment not in text:
        raise AssertionError(f'Missing {label}: {fragment}')

def main():
    for filename in PY_FILES:
        ast.parse((ROOT / filename).read_text(encoding='utf-8'), filename=filename)
    launchers = json.loads((ROOT / 'launchers.json').read_text(encoding='utf-8'))
    settings = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8'))
    assert settings['theme'] in {'system', 'light', 'dark'}
    assert settings['weather_enabled'] is True
    assert settings['low_memory_mode'] is True
    assert settings['wallpaper_mode'] == 'ambient' and settings['gpu_monitor_enabled'] is False
    assert settings['music_widget_enabled'] is True and settings['launch_animation'] is True
    assert settings['weather_display_mode'] == 'inline'
    assert settings['dock_width_ratio'] == 0.70
    assert settings['cursor_shake_to_locate'] is True
    assert settings['update_repo'] == 'Johnecky7/Veyra-Desktop'
    assert settings['wallpaper_video_interval_seconds'] == 8
    for command in ('veyra-files', 'veyra-terminal', 'veyra-forge', 'veyra-wallpaper', 'veyra-images'):
        assert any(item.get('command') == [command] for item in launchers), f'Missing launcher {command}'

    # Veyra Desktop is a separate X11 login session and delegates session/window-manager services to XFCE.
    session_assets = ROOT / 'assets' / 'veyra-desktop'
    session_script = (session_assets / 'veyra-session').read_text(encoding='utf-8')
    session_launcher = (session_assets / 'veyra-session-launcher').read_text(encoding='utf-8')
    session_desktop = (session_assets / 'veyra-session.desktop').read_text(encoding='utf-8')
    register_session = (session_assets / 'register-session.sh').read_text(encoding='utf-8')
    register_wrapper = (ROOT / 'register-session.sh').read_text(encoding='utf-8')
    install_src = (ROOT / 'install.sh').read_text(encoding='utf-8')
    uninstall_src = (ROOT / 'uninstall.sh').read_text(encoding='utf-8')
    for fragment, label in [
        ('XDG_CURRENT_DESKTOP="Veyra:XFCE"', 'Veyra desktop session identity'),
        ('XDG_SESSION_DESKTOP="veyra"', 'Veyra session desktop id'),
        ('VEYRA_SESSION_MODE="desktop"', 'Veyra desktop session marker'),
        ('exec "$STARTXFCE4"', 'delegation to supported XFCE session runtime'),
    ]:
        require(session_script, fragment, label)
    for fragment, label in [
        ('/usr/local/bin/veyra-session', 'display-manager session executable'),
        ('Name=Veyra Desktop', 'greeter display name'),
        ('Type=Application', 'X session entry type'),
        ('X-LightDM-DesktopName=Veyra Desktop', 'LightDM session display name'),
    ]:
        require(session_desktop, fragment, label)
    assert 'DesktopNames=' not in session_desktop, 'Avoid non-standard DesktopNames key rejected by desktop-file-validate'
    require(session_launcher, '.local/share/macdock-glass/assets/veyra-desktop/veyra-session', 'per-user Veyra session implementation')
    require(register_session, 'SESSION_FILES_DIR="$APP_DIR/assets/veyra-desktop"', 'session helpers stored in updater-managed assets')
    require(register_session, 'sudo install -D -m 755 "$SESSION_FILES_DIR/veyra-session-launcher"', 'system session launcher registration')
    require(register_wrapper, 'exec bash "$SOURCE_DIR/assets/veyra-desktop/register-session.sh"', 'root-level installer session wrapper')
    # The legacy XFCE/X11 login entry remains available for rollback, but the new installer
    # registers a separate labwc/Wayland session and does not depend on X11 or XFCE.
    for fragment, label in [
        ('SESSION_DIR="/usr/share/wayland-sessions"', 'Wayland display-manager session directory'),
        ('"$SESSION_DIR/veyra-wayland.desktop"', 'Wayland display-manager session registration'),
        ('/usr/local/bin/veyra-wayland-session', 'Wayland session launcher registration'),
        ('labwc', 'independent Wayland compositor'),
        ('GtkLayerShell', 'native Wayland panel surfaces'),
        ('gir1.2-gtk-3.0', 'Ubuntu GTK 3 introspection package'),
        ('gir1.2-gtklayershell-0.1', 'Ubuntu GTK Layer Shell introspection package'),
        ('libgtk-3-0', 'Ubuntu GTK 3 runtime package'),
        ('dnf install', 'Fedora package-manager support'),
        ('pacman -S', 'Arch-family package-manager support'),
        ('zypper', 'openSUSE package-manager support'),
        ('GDK_BACKEND=wayland', 'native GTK Wayland backend'),
        ('veyra_wayland_shell.py', 'Wayland-native shell installation'),
        ('rpm-ostree', 'explicit handling of atomic immutable systems'),
    ]:
        require(install_src, fragment, label)
    require((ROOT / 'veyra-wayland-session').read_text(encoding='utf-8'), 'unset DISPLAY', 'no inherited X11 display in Veyra session')
    require(uninstall_src, '/usr/share/xsessions/veyra.desktop', 'legacy X session uninstaller cleanup')
    require(uninstall_src, '/usr/share/wayland-sessions/veyra-wayland.desktop', 'Wayland session uninstaller cleanup')
    require(uninstall_src, 'getent passwd', 'multi-user session uninstaller safety')
    require((ROOT / 'updatectl.py').read_text(encoding='utf-8'), 'veyra-wayland-shell', 'Wayland-aware automatic rollback restart')
    require((ROOT / 'updatectl.py').read_text(encoding='utf-8'), '"cursorfx.py"', 'cursor shake helper included in Update Center managed files')
    require((ROOT / 'macdock.py').read_text(encoding='utf-8'), 'cursor_shake_to_locate', 'shake-to-locate preference')


    # Exercise the session environment and registration in a temporary sandbox.
    # CI runs as an unprivileged user; the fake sudo redirects writes into a temp root.
    wayland_env = dict(os.environ, DISPLAY=':99', XDG_SESSION_TYPE='wayland')
    wayland = subprocess.run([str(ROOT / 'veyra-session')], env=wayland_env, capture_output=True, text=True, timeout=5)
    assert wayland.returncode == 2 and 'wymaga sesji X11' in wayland.stderr
    if os.geteuid() != 0:
        with tempfile.TemporaryDirectory(prefix='veyra-session-test-') as session_tmp:
            sandbox = Path(session_tmp)
            home = sandbox / 'home'; home.mkdir()
            fakebin = sandbox / 'bin'; fakebin.mkdir()
            system_root = sandbox / 'system'
            capture = sandbox / 'session-env.txt'
            fake_start = fakebin / 'startxfce4'
            fake_start.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$XDG_CURRENT_DESKTOP" "$XDG_SESSION_DESKTOP" "$DESKTOP_SESSION" "$XDG_SESSION_TYPE" "$VEYRA_SESSION_MODE" > "$VEYRA_TEST_CAPTURE"\n',
                encoding='utf-8',
            )
            fake_start.chmod(0o755)
            fake_sudo = fakebin / 'sudo'
            fake_sudo.write_text(
                '#!/bin/bash\nset -e\nif [[ "$1" == "-v" ]]; then exit 0; fi\n'
                '[[ "$1" == "install" ]] || exit 88\nshift\ndest="${@: -1}"\n'
                'args=("${@:1:$#-1}")\nmkdir -p "$(dirname "$VEYRA_TEST_SYSTEM_ROOT$dest")"\n'
                'exec /usr/bin/install "${args[@]}" "$VEYRA_TEST_SYSTEM_ROOT$dest"\n',
                encoding='utf-8',
            )
            fake_sudo.chmod(0o755)
            env = dict(os.environ, HOME=str(home), PATH=f'{fakebin}:/usr/bin:/bin',
                       DISPLAY=':99', XDG_SESSION_TYPE='x11',
                       VEYRA_TEST_SYSTEM_ROOT=str(system_root), VEYRA_TEST_CAPTURE=str(capture))
            session_result = subprocess.run([str(ROOT / 'veyra-session')], env=env, capture_output=True, text=True, timeout=5)
            assert session_result.returncode == 0, session_result.stderr
            assert capture.read_text(encoding='utf-8').splitlines() == [
                'Veyra:XFCE', 'veyra', 'veyra', 'x11', 'desktop'
            ]
            register = subprocess.run(['bash', str(ROOT / 'register-session.sh')], env=env, capture_output=True, text=True, timeout=15)
            assert register.returncode == 0, register.stderr
            app_session = home / '.local/share/macdock-glass/assets/veyra-desktop'
            assert (app_session / 'veyra-session').is_file()
            assert (app_session / 'register-session.sh').is_file()
            assert (system_root / 'usr/local/bin/veyra-session').is_file()
            assert (system_root / 'usr/share/xsessions/veyra.desktop').is_file()
            # Re-running from the installed per-user directory must work without self-copy errors.
            rerun = subprocess.run(['bash', str(app_session / 'register-session.sh')], env=env, capture_output=True, text=True, timeout=15)
            assert rerun.returncode == 0, rerun.stderr

    # The native Wayland session must export Wayland variables, clear a stale DISPLAY,
    # and invoke labwc with Veyra's isolated config directory.
    if os.geteuid() != 0:
        with tempfile.TemporaryDirectory(prefix='veyra-wayland-session-test-') as session_tmp:
            sandbox = Path(session_tmp); home = sandbox / 'home'; home.mkdir()
            runtime = sandbox / 'runtime'; runtime.mkdir()
            fakebin = sandbox / 'bin'; fakebin.mkdir()
            capture = sandbox / 'wayland-session.txt'
            fake_labwc = fakebin / 'labwc'
            fake_labwc.write_text(
                '#!/bin/sh\nprintf "%s\\n" "${XDG_SESSION_TYPE-unset}" "${XDG_CURRENT_DESKTOP-unset}" "${GDK_BACKEND-unset}" "${QT_QPA_PLATFORM-unset}" "${MOZ_ENABLE_WAYLAND-unset}" "${SDL_VIDEODRIVER-unset}" "${DISPLAY-unset}" "$@" > "$VEYRA_TEST_CAPTURE"\n',
                encoding='utf-8',
            )
            fake_labwc.chmod(0o755)
            (home / '.config/veyra/labwc').mkdir(parents=True)
            (home / '.config/veyra/labwc/autostart').write_text('#!/bin/sh\n', encoding='utf-8')
            env = dict(os.environ, HOME=str(home), PATH=f'{fakebin}:/usr/bin:/bin',
                       XDG_RUNTIME_DIR=str(runtime), XDG_SESSION_TYPE='x11', DISPLAY=':77',
                       VEYRA_TEST_CAPTURE=str(capture))
            result = subprocess.run([str(ROOT / 'veyra-wayland-session')], env=env, capture_output=True, text=True, timeout=5)
            assert result.returncode == 0, result.stderr
            lines = capture.read_text(encoding='utf-8').splitlines()
            assert lines[:7] == ['wayland', 'Veyra', 'wayland', 'wayland', '1', 'wayland', 'unset'], lines
            assert lines[7:] == ['--config-dir', str(home / '.config/veyra/labwc')], lines

    # The Wayland shell is a separate GTK Layer Shell client and does not import X11/libwnck.
    wayland_src = (ROOT / 'veyra_wayland_shell.py').read_text(encoding='utf-8')
    require(wayland_src, 'Gtk.ApplicationWindow(application=self)', 'application-owned Wayland layer windows')
    require((ROOT / 'install.sh').read_text(encoding='utf-8'), 'Ponownie uruchomiono powłokę Wayland', 'hotfix restarts running Wayland shell')
    assert 'Gtk.Window(type=Gtk.WindowType.TOPLEVEL)' not in wayland_src, 'Layer windows must be tracked by Gtk.Application'
    assert 'font-weight: 650' not in wayland_src and 'max-width:' not in wayland_src, 'GTK 3 CSS must not use unsupported properties/values'
    for fragment, label in [
        ('gi.require_version("GtkLayerShell", "0.1")', 'GTK Layer Shell binding'),
        ('GtkLayerShell.init_for_window(window)', 'native Wayland layer surface'),
        ('GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.ON_DEMAND)', 'on-demand keyboard focus'),
        ('Gio.AppInfo.get_all()', 'freedesktop application launcher discovery'),
        ('check_latest(self.repo, APP_VERSION)', 'Wayland Update Center release check'),
        ('download_release(info, Path(temp_dir))', 'in-app update download'),
        ('install_release(archive, expected_version=expected', 'transactional in-app update install'),
        ('start_watchdog=True, confirmation_seconds=20', 'independent update rollback watchdog'),
        ('def _show_pending_update_confirmation(self)', 'first-launch update confirmation UI'),
        ('confirm_pending_update()', 'keep successful Wayland update'),
        ('rollback_pending_update(restart=False)', 'manual Wayland update rollback'),
        ('GLib.timeout_add_seconds(900, self._periodic_update_check)', 'periodic background update checks'),
        ('MPRIS', 'media session integration'),
        ('previous_repo.casefold() == "johnecky7/veyra"', 'migration from the old private update channel'),
    ]:
        require(wayland_src, fragment, label)
    assert 'import Wnck' not in wayland_src and 'xprop' not in wayland_src, 'Wayland shell must not depend on X11/libwnck'

    main_src = (ROOT / 'macdock.py').read_text(encoding='utf-8')
    # Exercise the GTK-independent single-pass workspace grouping function.
    workspace_tree = ast.parse(main_src, filename='macdock.py')
    workspace_node = next(
        node for node in workspace_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == 'group_windows_by_workspace'
    )
    workspace_ns = {}
    exec(compile(ast.Module(body=[workspace_node], type_ignores=[]), 'macdock.py', 'exec'), workspace_ns)

    class _FakeWorkspace:
        def __init__(self, number): self.number = number
        def get_number(self): return self.number

    class _FakeWindow:
        def __init__(self, number, kind=1, skipped=False):
            self.workspace = _FakeWorkspace(number) if number is not None else None
            self.kind = kind
            self.skipped = skipped
        def is_skip_tasklist(self): return self.skipped
        def get_window_type(self): return self.kind
        def get_workspace(self): return self.workspace

    fake_windows = [
        _FakeWindow(0), _FakeWindow(1), _FakeWindow(0, skipped=True),
        _FakeWindow(1, kind=9), _FakeWindow(None), _FakeWindow(2),
    ]
    grouped = workspace_ns['group_windows_by_workspace'](fake_windows, 2, (1, 2))
    assert grouped == [[fake_windows[0]], [fake_windows[1]]], 'Workspace grouping must include only eligible windows in a single pass'

    geometry_node = next(
        node for node in workspace_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == 'is_borderless_fullscreen_geometry'
    )
    geometry_ns = {}
    exec(compile(ast.Module(body=[geometry_node], type_ignores=[]), 'macdock.py', 'exec'), geometry_ns)

    class _FakeMonitor:
        def __init__(self, x, y, width, height):
            self.x, self.y, self.width, self.height = x, y, width, height

    monitors = [_FakeMonitor(0, 0, 1920, 1080), _FakeMonitor(1920, 0, 1920, 1080)]
    covers_monitor = geometry_ns['is_borderless_fullscreen_geometry']
    assert covers_monitor(1920, 0, 1920, 1080, monitors), 'Borderless fullscreen must be detected on a secondary monitor'
    assert not covers_monitor(0, 0, 1910, 1040, monitors), 'A maximized window that leaves the work area visible must not be fullscreen'

    launch_src = main_src.split('class LaunchPointerAnimation:', 1)[1].split('\n\nclass MacDockApp:', 1)[0]
    require(launch_src, 'matched.pulse_launch()', 'launch feedback is drawn on the dock icon')
    assert 'Gtk.Window' not in launch_src, 'Launch feedback must not create a floating window'
    assert 'pointer.get_position' not in launch_src and 'set_pass_through' not in launch_src, 'Launch feedback must not follow or overlay the pointer'
    assert 'class LaunchPointerAnimation(Gtk.Window):' not in main_src
    require(main_src, 'def group_windows_by_workspace(', 'single-pass workspace window grouping')
    require(main_src, 'if signature == self._render_signature', 'skip rebuilding unchanged workspace widgets')
    require(main_src, 'def pulse_launch(self):', 'dock-local launch feedback')
    require(main_src, 'signature == self._marker_signature', 'skip repeated dock window matching')
    dock_icon_src = main_src.split('class DockIcon(Gtk.Button):', 1)[1].split('\n\nclass ControlCenter', 1)[0]
    require(dock_icon_src, 'self.set_size_request(cell_size, cell_size)', 'dock icon button has a square allocation')
    require(dock_icon_src, 'self.image.set_size_request(size, size)', 'dock icon artwork always renders in a square')
    assert 'self.image.set_margin_bottom' not in dock_icon_src, 'hover must not stretch or shift the dock icon'
    assert 'GLib.timeout_add(16, self._animate)' not in dock_icon_src, 'hover must not run a geometry-changing frame loop'
    require(main_src, 'def is_borderless_fullscreen_geometry(', 'multi-monitor borderless fullscreen detection')
    require(main_src, 'self._fullscreen_query_errors >= 6', 'fail-open fullscreen recovery')
    require(main_src, 'window.connect("state-changed", self._schedule_fullscreen_check)', 'fullscreen state changes are observed')
    require(main_src, 'GLib.timeout_add(350, self._apply_cursor_settings_async)', 'cursor settings are reapplied after fullscreen')
    for fragment, label in [
        ('VERSION = APP_VERSION', 'dynamic release version'),
        ('def _sync_wallpaper_cycle(self)', 'Live Scene timer'),
        ('"--no-reload"', 'low-cost video frame wallpaper updates'),
        ('icon.pulse_minimize()', 'dock icon minimize pulse'),
        ('def set_minimize_icon_geometry(self, win, target=None)', 'native iconify target geometry'),
        ('win.set_icon_geometry(x, y', 'EWMH minimize target hint'),
        ('def show_update_center(self, _widget=None)', 'GitHub Update Center'),
        ('Historia wydań · rozwiń, aby zobaczyć szczegóły', 'expandable release history'),
        ('Gtk.Expander()', 'expandable release details'),
        ('check_release_catalog', 'release catalog fetch'),
        ('Gtk.Label(label=\"Aktualizuj\")', 'persistent top-bar update action'),
        ('install_release(', 'one-click release installation'),
        ('def _restart_after_update(self)', 'post-update shell restart'),
        ('weather_enabled', 'topbar weather control'),
        ('weather_float_window.hide()', 'legacy floating weather card stays hidden'),
        ('weather_inline_v0124_migrated', 'one-time migration to top-bar weather'),
        ('Gtk.MenuItem(label="Pogoda w górnym pasku ✓")', 'top-bar weather menu'),
        ('DATA_DIR / "assets" / "weather"', 'colored weather SVG assets'),
        ('playerctl', 'MPRIS music widget'),
        ('class LaunchPointerAnimation', 'launch icon animation'),
        ('cache_clear()', 'bounded icon cache invalidation'),
        ('GLib.timeout_add_seconds(1800, self._weather_timer_tick)', 'weather refresh interval'),
        ('self.settings["pointer_trail"] = False', 'no fullscreen cursor overlay'),
        ('class WorkspaceTransition', 'workspace transition'),
        ('class MinimizeAnimation', 'minimize bridge'),
        ('Gtk.Button(label="+")', 'workspace add control'),
        ('Gtk.MenuButton(label="⋯")', 'workspace options control'),
        ('def _delete_workspace(self, index)', 'workspace deletion handler'),
        ('len(spaces) <= 1', 'one-workspace minimum'),
        ('confirm_action(', 'destructive action confirmation'),
        ('change_workspace_count(len(spaces) - 1)', 'workspace deletion count update'),
        ('def handle_drag_drop(self, source, destination, after=False)', 'directional dock drag reorder'),
        ('def handle_task_drag_drop(self, source, destination, after=False)', 'top-bar task card drag routing'),
        ('setup_reorder_drag(\n                    button,\n                    self._task_key(win),\n                    self.handle_task_drag_drop,', 'native GTK task-card drag source'),
        ('widget.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, targets, Gdk.DragAction.MOVE)', 'native GTK drag threshold'),
        ('native_drag_begin', 'drag click suppression'),
        ('_veyra_drag_suppress_click', 'drag-end click suppression'),
        ('def finish_drag(target, *_args)', 'drag completion cleanup'),
        ('Gtk.drag_begin_with_coordinates(', 'threshold-based task-card drag start'),
        ('destination.startswith("workspace:")', 'drop task card onto workspace'),
        ('win.move_to_workspace(target_workspace)', 'move live window to selected workspace'),
        ('def _reorder_task_drop(self, source, destination, after=False)', 'before/after task-card reorder'),
        ('def reorder_task_keys(displayed_keys, source, destination=None, after=False)', 'deterministic visible task ordering'),
        ('task_row_drop = source.startswith("task:") and destination == "task-row"', 'empty task-strip drop target'),
        ('self._update_check_queue = []', 'queued manual update refresh state'),
        ('queue.append(request)', 'manual refresh waits for active background request'),
        ('button.workspace-card.drop-target', 'workspace drop target highlight'),
        ('after=after', 'dock drop insertion side'),
        ('minimize-flash', 'non-bouncing minimize feedback'),
        ('def _minimize_to_target(self, win, target)', 'dock icon minimize target'),
        ('dock.show_dock()', 'reveal dock before icon geometry'),
        ('def open_preferences(self)', 'panel preferences'),
        ('Otwórz Veyra Wallpaper', 'wallpaper settings page'),
        ('Otwórz Veyra Images', 'image viewer settings page'),
    ]:
        require(main_src, fragment, label)
    assert 'nvidia-smi' not in main_src and 'gpu_busy_percent' not in main_src and 'self.gpu_box' not in main_src, 'GPU polling widget must stay removed from the dock'
    dock_icon_src = main_src.split('class DockIcon(Gtk.Button):', 1)[1].split('class ControlCenter(', 1)[0]
    require(dock_icon_src, 'self.set_size_request(cell_size, cell_size)', 'square dock icon cell')
    require(dock_icon_src, 'self.image.set_size_request(size, size)', 'square dock icon artwork')
    assert 'self.image.set_margin_bottom' not in dock_icon_src, 'Hover must not change dock icon geometry'
    assert 'GLib.timeout_add(16, self._animate)' not in dock_icon_src, 'Hover must not run a geometry-changing frame loop'
    assert 'self.music_artist_label' not in main_src, 'Classic compact dock must not add the oversized artist row'
    require(main_src, 'self.music_button.set_size_request(max(220, round(252 * factor)), max(32, round(36 * factor)))', 'classic compact music controller size')
    require(main_src, 'def enable_fatal_crash_log()', 'native crash diagnostics')
    require(main_src, 'faulthandler.enable(file=_FATAL_LOG_STREAM, all_threads=True)', 'faulthandler captures thread stacks')
    require(main_src, 'return max(40, min(64, round(62 * self.dock_scale_factor())))', 'higher edge-anchored dock geometry')
    require(main_src, 'def _tick_music(self):', 'MPRIS metadata poll')
    require(main_src, 'def _update_music_progress(self):', 'MPRIS progress timer')
    require(main_src, 'def _music_seek_commit(self, _scale, _event):', 'MPRIS seek commit')
    require(main_src, 'self._music_progress_source = GLib.timeout_add_seconds(1, self._update_music_progress)', 'one-second music progress display')
    require(main_src, 'playerctl", "--player", str(self.music_state["player"]), "position"', 'MPRIS seek command')
    require(main_src, 'loop Playlist', 'MPRIS repeat playlist control')
    require(main_src, 'def show_network_info(self, *_args):', 'local and public IP diagnostics')
    require(main_src, 'parse_ip_command_output(', 'normalized address and gateway parsing')
    require(main_src, 'parse_geolocation_payload(provider_name, raw_geo)', 'provider-fallback weather geolocation')
    require(main_src, 'if not self.settings.get("weather_v0123_migrated"):', 'one-time weather enablement and stale geolocation migration')
    require(main_src, 'if "prefer-light" in scheme:', 'explicit system light-mode preference')
    require(main_src, 'GLib.timeout_add(350, lambda: (setattr(target, "_veyra_drag_suppress_click", False), False)[1])', 'native drag click suppression')
    require(main_src, 'task_wrap.pack_start(overflow, False, False, 0)', 'per-window overflow menu as sibling to task button')
    require(main_src, 'menu_popup(menu, self, event)', 'dock context menu pointer anchoring')
    require(main_src, 'if getattr(self.app, "_fullscreen_suppressed", False):\n            return True', 'skip music polling while fullscreen game is active')
    require(main_src, 'or self._music_seek_pending:', 'do not overwrite the user seek position while dragging')
    require(main_src, 'def _clicked(self, *_args):\n        if getattr(self, "_veyra_drag_suppress_click", False):', 'prevent dock click after a drag')
    require(main_src, 'self._music_progress_source', 'music progress source cleanup')
    require(main_src, "def _current_windows(self):", 'top-bar task window discovery')
    require(main_src, "def _task_workspace_number(win):", 'top-bar workspace marker')
    require(main_src, 'topbar-empty-tasks', 'visible empty state for task cards')
    require(main_src, 'top-task-workspace-badge', 'workspace badge on cards from other desktops')
    task_discovery = main_src.split('    def _current_windows(self):', 1)[1].split('\n    def ', 1)[0]
    assert 'is_skip_tasklist' not in task_discovery, 'Task cards must not disappear merely because a client sets SKIP_TASKLIST'
    assert 'get_workspace() != workspace' not in task_discovery, 'Task cards must include windows from other workspaces'
    assert 'class PointerTrailOverlay' not in main_src
    assert 'Wobble Lite' not in main_src and 'self.settings[\"window_motion\"]' not in main_src
    assert main_src.count('self.fullscreen()') == 1, 'Only explicit Overview may be fullscreen'

    wallpaper = (ROOT / 'wallpaperctl.py').read_text(encoding='utf-8')
    for fragment in ('xfce4-desktop', 'last-image', 'image-style', "rstrip(':')", 'def apply', 'def restore', 'reload_desktop'):
        require(wallpaper, fragment, f'wallpaper controller {fragment}')
    wallpaper_app = (ROOT / 'veyra_wallpaper.py').read_text(encoding='utf-8')
    for fragment in ('class VeyraWallpaper', 'Wybierz zdjęcie', 'Live Wallpaper', 'sample_rate = max(0.02, min(1.0, 24.0 / duration))', 'ffprobe', 'wallpaper_playlist', 'ffmpeg'):
        require(wallpaper_app, fragment, f'wallpaper app {fragment}')
    viewer = (ROOT / 'veyra_images.py').read_text(encoding='utf-8')
    for fragment in ('class VeyraImages', 'def zoom_in', 'def zoom_out', 'def fit', 'def rotate_left', 'new_from_file'):
        require(viewer, fragment, f'image viewer {fragment}')
    files_app = (ROOT / 'veyra_files.py').read_text(encoding='utf-8')
    require(files_app, 'subprocess.Popen(["veyra-images"', 'Veyra Files opens images in Veyra Images')
    require(files_app, 'Otwórz w Veyra Images', 'image context menu entry')

    forge = (ROOT / 'veyra_forge.py').read_text(encoding='utf-8')
    require(forge, 'tempfile.mkstemp(', 'collision-safe atomic settings writes in Forge')
    require(forge, 'os.replace(temp, SETTINGS_FILE)', 'atomic Forge settings replacement')
    wallpaper_app = (ROOT / 'veyra_wallpaper.py').read_text(encoding='utf-8')
    require(wallpaper_app, 'tempfile.mkstemp(', 'collision-safe atomic settings writes in Wallpaper')
    require(wallpaper_app, 'os.replace(temp, SETTINGS_FILE)', 'atomic Wallpaper settings replacement')
    for fragment in ('def _apply_forge_style', '"light"', '"dark"', '"aurora"', 'self.style_combo', 'HIDDEN_LEGACY_MODS'):
        require(forge, fragment, f'Forge theme {fragment}')
    assert 'text-align:' not in forge, 'GTK3 does not support CSS text-align'
    assert 'subprocess.Popen' not in forge and 'shell=True' not in forge, 'Forge mods must not execute arbitrary code'
    assert 'if kind == "cursor"' not in forge, 'Cursor configuration belongs in Veyra Preferences, not Forge'
    require(forge, 'action.get("type") not in {"setting", "xfconf"}', 'Forge hides unsupported legacy actions')
    assert '"dock-clock"' in forge and '"mouse-trail"' in forge, 'Legacy clock/mouse mods must stay hidden'

    # GitHub updater input/version parsing is local and does not make network calls.
    import importlib.util
    updater_spec = importlib.util.spec_from_file_location("veyra_updatectl_test", ROOT / "updatectl.py")
    updater = importlib.util.module_from_spec(updater_spec)
    assert updater_spec.loader is not None
    updater_spec.loader.exec_module(updater)
    assert updater.normalize_repo("openai/veyra-shell") == ("openai", "veyra-shell")
    assert updater.normalize_repo("https://github.com/OpenAI/Veyra.git") == ("OpenAI", "Veyra")
    assert updater.version_key("v0.9.2") > updater.version_key("0.9.1")
    assert updater.version_key("0.9.2-rc1") < updater.version_key("0.9.2")
    assert updater.version_key("0.9.2-alpha.10") > updater.version_key("0.9.2-alpha.2")
    assert updater.version_key("0.9.2+build.5") == updater.version_key("0.9.2")
    assert updater.APP_VERSION == '0.12.12'
    updater_source = (ROOT / 'updatectl.py').read_text(encoding='utf-8')
    require(updater_source, '"--update", nargs="?"', 'single-command update workflow')
    require(updater_source, 'start_watchdog=True', 'single-command update has automatic rollback protection')
    require(updater_source, '_restart_shell_after_rollback()', 'single-command update restarts the running desktop shell')
    widgets_spec = importlib.util.spec_from_file_location('veyra_widgets_test', ROOT / 'veyra_widgets.py')
    widgets = importlib.util.module_from_spec(widgets_spec)
    assert widgets_spec.loader is not None
    widgets_spec.loader.exec_module(widgets)
    assert widgets.weather_condition(71) == ('Lekki śnieg', 'snow')
    assert widgets.weather_condition(63) == ('Deszcz', 'rain')
    assert widgets.weather_condition(0, is_day=False) == ('Bezchmurna noc', 'night')
    players = ('Paused\tPodcast\tHost\tspotify\nPlaying\tSong A\tArtist A\tspotify')
    current = widgets.parse_playerctl_output(players)
    assert current and current['status'] == 'playing' and current['title'] == 'Song A'
    assert widgets.parse_playerctl_output('') is None
    assert widgets.compact_track_label(current, 12).endswith('…')
    timed = widgets.parse_playerctl_output('Playing\tLong Song\tArtist\tspotify\t210000000')
    assert timed and timed['duration_seconds'] == 210.0
    assert widgets.format_media_time(65) == '1:05'
    assert widgets.format_media_time(3661) == '1:01:01'
    geo = widgets.parse_geolocation_payload('ipwho', {
        'success': True, 'ip': '203.0.113.8', 'latitude': 52.23, 'longitude': 21.01,
        'city': 'Warszawa', 'region': 'Mazowieckie', 'country': 'Poland'
    })
    assert geo and geo['location'] == 'Warszawa, Mazowieckie' and geo['provider'] == 'ipwho'
    assert widgets.parse_geolocation_payload('ipinfo', {'loc': '91,181'}) is None
    address_payload = json.dumps([
        {'ifname': 'lo', 'operstate': 'UNKNOWN', 'addr_info': [{'local': '127.0.0.1', 'prefixlen': 8}]},
        {'ifname': 'enp3s0', 'operstate': 'UP', 'addr_info': [
            {'local': '192.168.1.42', 'prefixlen': 24},
            {'local': 'fe80::1', 'prefixlen': 64},
            {'local': '169.254.1.2', 'prefixlen': 16},
        ]},
    ])
    routes4 = json.dumps([{'dst': 'default', 'gateway': '192.168.1.1', 'dev': 'enp3s0'}])
    routes6 = json.dumps([{'dst': 'default', 'gateway': 'fe80::1', 'dev': 'enp3s0'}])
    network = widgets.parse_ip_command_output(address_payload, routes4, routes6)
    assert network['interfaces'] == [{'name': 'enp3s0', 'state': 'UP', 'addresses': ['192.168.1.42/24']}]
    assert network['gateways'][0]['gateway'] == '192.168.1.1'
    assert widgets.valid_ip_address('8.8.8.8', public=True) == '8.8.8.8'
    assert widgets.valid_ip_address('192.168.1.1', public=True) is None
    assert 'VERSION' in updater.MANAGED_FILES
    assert 'desktopctl.py' in updater.MANAGED_FILES, 'updater must ship the desktop selection bugfix'
    assert 'veyra_widgets.py' in updater.MANAGED_FILES
    assert 'veyra_wayland_shell.py' in updater.MANAGED_FILES
    assert 'veyra-session' not in updater.MANAGED_FILES, 'legacy 0.9.x updater transfers session helpers through assets/'
    assert callable(updater.check_release_catalog)
    require((ROOT / 'updatectl.py').read_text(encoding='utf-8'), 'GitHub odrzucił token logowania', 'actionable private GitHub authentication error')
    # The release catalog keeps full release notes and marks prereleases as non-installable.
    from unittest import mock as updater_mock
    fake_releases = [
        {'tag_name': 'v0.9.3', 'name': 'Veyra 0.9.3', 'published_at': '2026-12-28T10:00:00Z', 'body': '- Release history panel', 'assets': [], 'html_url': 'https://github.com/owner/veyra/releases/tag/v0.9.3'},
        {'tag_name': 'v0.9.4-rc1', 'name': 'Veyra 0.9.4 RC1', 'published_at': '2026-12-29T10:00:00Z', 'body': 'Preview', 'prerelease': True, 'assets': [], 'html_url': 'https://github.com/owner/veyra/releases/tag/v0.9.4-rc1'},
        {'tag_name': 'v0.9.2', 'name': 'Veyra 0.9.2', 'published_at': '2026-12-20T10:00:00Z', 'body': 'Updater', 'assets': [], 'html_url': 'https://github.com/owner/veyra/releases/tag/v0.9.2'},
    ]
    with updater_mock.patch.object(updater, '_request_json_list', return_value=fake_releases):
        catalog = updater.check_release_catalog('owner/veyra', '0.9.2')
    assert catalog['latest_version'] == 'v0.9.3' and catalog['update_available'] is True
    assert [item['latest_version'] for item in catalog['releases']] == ['v0.9.4-rc1', 'v0.9.3', 'v0.9.2']
    assert catalog['releases'][0]['prerelease'] is True and catalog['releases'][0]['update_available'] is False
    assert catalog['releases'][1]['update_available'] is True
    assert 'Release history panel' in catalog['releases'][1]['body']

    # Test the GTK-independent task ordering function without importing Gtk/Wnck.
    main_tree = ast.parse(main_src, filename='macdock.py')
    reorder_node = next(node for node in main_tree.body if isinstance(node, ast.FunctionDef) and node.name == 'reorder_task_keys')
    reorder_ns = {}
    exec(compile(ast.Module(body=[reorder_node], type_ignores=[]), 'macdock.py', 'exec'), reorder_ns)
    reorder = reorder_ns['reorder_task_keys']
    assert reorder(['task:1', 'task:2', 'task:3'], 'task:3', 'task:1') == ['task:3', 'task:1', 'task:2']
    assert reorder(['task:1', 'task:2', 'task:3'], 'task:1', 'task:3', after=True) == ['task:2', 'task:3', 'task:1']
    assert reorder(['task:1', 'task:2', 'task:3'], 'task:2', None) == ['task:1', 'task:3', 'task:2']
    assert reorder(['task:1', 'task:2'], 'task:9', None) is None
    assert reorder(['task:1', 'task:2'], 'task:1', 'task:9') is None

    # GitHub auth headers are assembled from the live CLI token and never persisted.
    with updater_mock.patch.object(updater, '_github_token', return_value='unit-test-token'):
        assert updater._headers()['Authorization'] == 'Bearer unit-test-token'

    # Temporary network errors are retried and a later successful response is decoded.
    class _FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, _limit): return b'{"ok":true}'
    with updater_mock.patch.object(updater, '_github_token', return_value=None), \
         updater_mock.patch.object(updater.urllib.request, 'urlopen', side_effect=[OSError('temporary'), _FakeResponse()]), \
         updater_mock.patch.object(updater.time, 'sleep'):
        assert updater._request_json_payload('https://api.github.com/repos/owner/repo/releases') == {'ok': True}

    with updater_mock.patch.object(updater, '_github_token', return_value='unit-test-token'), \
         updater_mock.patch.object(updater.urllib.request, 'urlopen', side_effect=updater.urllib.error.HTTPError(
             'https://api.github.com/repos/owner/repo/releases', 401, 'Unauthorized', {}, None)):
        try:
            updater._request_json_payload('https://api.github.com/repos/owner/repo/releases')
        except RuntimeError as exc:
            assert 'gh auth refresh' in str(exc)
        else:
            raise AssertionError('Updater did not explain how to refresh an invalid GitHub token')

    # Release-asset downloads retry transient failures and use the authenticated API asset URL.
    class _FakeBinaryResponse:
        def __init__(self, data): self.stream = io.BytesIO(data)
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, limit): return self.stream.read(limit)
    with tempfile.TemporaryDirectory(prefix='veyra-updater-download-test-') as download_tmp:
        memory_zip = io.BytesIO()
        with zipfile.ZipFile(memory_zip, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('veyra-shell-0.9.9/install.sh', '#!/bin/sh\nexit 0\n')
            archive.writestr('veyra-shell-0.9.9/VERSION', '0.9.9\n')
        asset_info = {
            'latest_version': 'v0.9.9',
            'assets': [{'name': 'veyra-shell-0.9.9.zip', 'url': 'https://api.github.com/repos/owner/repo/releases/assets/123'}],
        }
        with updater_mock.patch.object(updater, '_github_token', return_value='unit-test-token'), \
             updater_mock.patch.object(updater.urllib.request, 'urlopen', side_effect=[OSError('temporary'), _FakeBinaryResponse(memory_zip.getvalue())]), \
             updater_mock.patch.object(updater.time, 'sleep'):
            downloaded = updater.download_release(asset_info, Path(download_tmp))
        assert downloaded.name == 'veyra-shell-v0.9.9.zip' and downloaded.is_file()

    with updater_mock.patch.object(updater, '_request_json_list', return_value=[]):
        empty_catalog = updater.check_release_catalog('owner/veyra', '0.9.4')
    assert empty_catalog['no_releases'] is True
    assert empty_catalog['update_available'] is False
    assert empty_catalog['releases'] == []
    # Reject path traversal archives before any destination write.
    with tempfile.TemporaryDirectory(prefix='veyra-updater-zip-safety-') as zip_tmp:
        bad_zip = Path(zip_tmp) / 'unsafe.zip'
        with zipfile.ZipFile(bad_zip, 'w') as archive:
            archive.writestr('../outside.txt', 'must-not-escape')
        with zipfile.ZipFile(bad_zip) as archive:
            try:
                updater._verify_archive(archive)
            except RuntimeError as exc:
                assert 'Niebezpieczna ścieżka' in str(exc)
            else:
                raise AssertionError('Updater accepted a ZIP path traversal entry')

    # A full update is applied transactionally and preserves per-user settings.
    with tempfile.TemporaryDirectory(prefix='veyra-updater-test-') as update_tmp:
        update_root = Path(update_tmp)
        fake_home = update_root / 'home'; fake_home.mkdir()
        app_dir = fake_home / '.local/share/macdock-glass'
        app_dir.mkdir(parents=True)
        (app_dir / 'VERSION').write_text('0.9.1\n', encoding='utf-8')
        (app_dir / 'macdock.py').write_text('# old shell\n', encoding='utf-8')
        config_dir = fake_home / '.config/macdock-glass'; config_dir.mkdir(parents=True)
        settings_before = '{"theme":"dark","user_option":true}\n'
        launchers_before = '[{"name":"My app","command":["my-app"]}]\n'
        (config_dir / 'settings.json').write_text(settings_before, encoding='utf-8')
        (config_dir / 'launchers.json').write_text(launchers_before, encoding='utf-8')
        source_root = update_root / 'source' / 'veyra-shell-0.9.2'
        (source_root / 'assets').mkdir(parents=True)
        session_asset_root = source_root / 'assets' / 'veyra-desktop'
        session_asset_root.mkdir(parents=True)
        for session_file in ('veyra-session', 'veyra-session-launcher', 'veyra-session.desktop', 'register-session.sh'):
            shutil.copy2(ROOT / 'assets' / 'veyra-desktop' / session_file, session_asset_root / session_file)
        (source_root / 'mods').mkdir()
        (source_root / 'install.sh').write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
        (source_root / 'VERSION').write_text('0.9.2\n', encoding='utf-8')
        for managed in updater.MANAGED_FILES:
            if managed == 'VERSION':
                continue
            (source_root / managed).write_text('#!/usr/bin/env python3\n# new release\n', encoding='utf-8')
        for icon_name in updater.APP_ICONS:
            (source_root / 'assets' / f'{icon_name}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>\n', encoding='utf-8')
        (source_root / 'assets' / 'veyra_widgets.py').write_text('# test widgets helper\n', encoding='utf-8')
        (source_root / 'mods' / 'new-mod.json').write_text('{"id":"new-mod"}\n', encoding='utf-8')
        update_zip = update_root / 'release.zip'
        with zipfile.ZipFile(update_zip, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for path in source_root.rglob('*'):
                if path.is_file():
                    archive.write(path, path.relative_to(source_root.parent))
        old_home = os.environ.get('HOME')
        os.environ['HOME'] = str(fake_home)
        old_state = (updater.STATE_DIR, updater.PENDING_UPDATE_FILE)
        try:
            updater.STATE_DIR = fake_home / '.local/share/veyra-shell'
            updater.PENDING_UPDATE_FILE = updater.STATE_DIR / 'pending-update.json'
            with updater_mock.patch.object(updater.os, 'geteuid', return_value=1000), updater_mock.patch.object(updater, '_start_pending_watchdog'):
                applied = updater.install_release(
                    update_zip, expected_version='v0.9.2', app_dir=app_dir,
                    start_watchdog=True, confirmation_seconds=20,
                )
            assert applied['confirmation_seconds'] == '20'
            assert updater.read_pending_update() is not None
            assert updater.confirm_pending_update() is True
            assert updater.read_pending_update() is None
        finally:
            updater.STATE_DIR, updater.PENDING_UPDATE_FILE = old_state
            if old_home is None:
                os.environ.pop('HOME', None)
            else:
                os.environ['HOME'] = old_home
        assert applied['version'] == '0.9.2'
        assert Path(applied['backup']).is_dir()
        assert (app_dir / 'macdock.py').read_text(encoding='utf-8').find('new release') >= 0
        installed_session_assets = app_dir / 'assets' / 'veyra-desktop'
        assert (installed_session_assets / 'veyra-session').is_file()
        assert os.access(installed_session_assets / 'veyra-session', os.X_OK)
        assert (installed_session_assets / 'register-session.sh').is_file()
        assert (installed_session_assets / 'veyra-session-launcher').is_file()
        assert (installed_session_assets / 'veyra-session.desktop').is_file()
        assert (app_dir / 'assets' / 'veyra-shell.svg').is_file()
        assert (fake_home / '.local/share/veyra-shell/mods/new-mod.json').is_file()
        assert (config_dir / 'settings.json').read_text(encoding='utf-8') == settings_before
        assert (config_dir / 'launchers.json').read_text(encoding='utf-8') == launchers_before
    # A pending update can be explicitly confirmed, or restored from its complete backup.
    with tempfile.TemporaryDirectory(prefix='veyra-update-rollback-test-') as tmp:
        fake_home = Path(tmp) / 'home'; fake_home.mkdir()
        state_dir = fake_home / '.local/share/veyra-shell'
        backup_root = state_dir / 'backups'; backup = backup_root / 'update-backup'
        app_live = fake_home / '.local/share/macdock-glass'
        mods_live = state_dir / 'mods'
        icons_live = fake_home / '.local/share/icons/hicolor/scalable/apps'
        app_live.mkdir(parents=True); mods_live.mkdir(parents=True); icons_live.mkdir(parents=True)
        (app_live / 'VERSION').write_text('0.9.4\n', encoding='utf-8')
        (app_live / 'shell.py').write_text('new shell', encoding='utf-8')
        (mods_live / 'new.json').write_text('{}', encoding='utf-8')
        (icons_live / 'veyra.svg').write_text('<svg/>', encoding='utf-8')
        for label, live in (('application', app_live), ('mods', mods_live), ('icons', icons_live)):
            (backup / label).parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(live, backup / label)
        old_home = os.environ.get('HOME')
        os.environ['HOME'] = str(fake_home)
        old_values = (updater.STATE_DIR, updater.PENDING_UPDATE_FILE, updater.APP_DIR, updater.MOD_DIR, updater.ICON_DIR)
        try:
            updater.STATE_DIR = state_dir
            updater.PENDING_UPDATE_FILE = state_dir / 'pending-update.json'
            updater.APP_DIR, updater.MOD_DIR, updater.ICON_DIR = app_live, mods_live, icons_live
            updater._write_pending_update({'version':'0.9.4','previous_version':'0.9.3','backup':str(backup),'created_at':time.time(),'deadline':time.time()+30})
            assert updater.read_pending_update() is not None
            assert updater.confirm_pending_update() is True
            assert updater.read_pending_update() is None
            # Create a second pending state and verify every managed tree is restored.
            (app_live / 'VERSION').write_text('0.9.5\n', encoding='utf-8')
            (app_live / 'shell.py').write_text('broken shell', encoding='utf-8')
            (mods_live / 'new.json').write_text('broken', encoding='utf-8')
            (icons_live / 'veyra.svg').write_text('<svg>broken</svg>', encoding='utf-8')
            updater._write_pending_update({'version':'0.9.5','previous_version':'0.9.3','backup':str(backup),'created_at':time.time(),'deadline':time.time()+30})
            restored = updater.rollback_pending_update(restart=False)
            assert restored['rolled_back'] is True and restored['restored_version'] == '0.9.3'
            assert (app_live / 'VERSION').read_text(encoding='utf-8').strip() == '0.9.4'
            assert (app_live / 'shell.py').read_text(encoding='utf-8') == 'new shell'
            assert (mods_live / 'new.json').read_text(encoding='utf-8') == '{}'
            assert (icons_live / 'veyra.svg').read_text(encoding='utf-8') == '<svg/>'
            assert updater.read_pending_update() is None
            # The independent watchdog follows the same rollback path after the deadline.
            (app_live / 'VERSION').write_text('0.9.6\n', encoding='utf-8')
            (app_live / 'shell.py').write_text('unbootable shell', encoding='utf-8')
            updater._write_pending_update({'version':'0.9.6','previous_version':'0.9.3','backup':str(backup),'created_at':time.time()-30,'deadline':time.time()-1})
            with updater_mock.patch.object(updater, '_restart_shell_after_rollback'):
                assert updater.watch_pending_update() == 0
            assert (app_live / 'shell.py').read_text(encoding='utf-8') == 'new shell'
            assert updater.read_pending_update() is None
        finally:
            updater.STATE_DIR, updater.PENDING_UPDATE_FILE, updater.APP_DIR, updater.MOD_DIR, updater.ICON_DIR = old_values
            if old_home is None: os.environ.pop('HOME', None)
            else: os.environ['HOME'] = old_home

    for invalid in ("", "owner", "https://example.com/a/b", "owner/name/extra"):
        try:
            updater.normalize_repo(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Updater accepted invalid repository: {invalid!r}")

    desktopctl = (ROOT / 'desktopctl.py').read_text(encoding='utf-8')
    require(desktopctl, 'GTK_SELECTION_CSS', 'rounded native desktop selection style')
    require(desktopctl, 'restore_selection_style()', 'selection style restore')
    cursor = (ROOT / 'cursorctl.py').read_text(encoding='utf-8')
    require(cursor, 'Veyra-Obsidian', 'black Veyra cursor')
    require(cursor, 'Veyra-Pearl', 'white Veyra cursor')
    require(cursor, 'THEME_REVISION = "3"', 'self-contained cursor theme revision')
    require(cursor, 'ICON_ROOT = HOME / ".icons"', 'Xcursor standard per-user theme path')
    require(cursor, 'COMPILED_ROOT = ROOT / "assets" / "cursors" / "compiled"', 'bundled compiled Xcursor path')
    require(cursor, 'def _valid_xcursor(', 'real Xcursor binary validation')
    assert 'rsvg-convert' not in cursor and 'xcursorgen' not in cursor, 'Runtime cursor setup must not require external render/build tools'
    assert 'pointer trail' in cursor.lower() and 'no pointer trail' in cursor.lower(), 'Cursor code must explicitly avoid trails'
    cursor_shapes = ('arrow', 'hand', 'text', 'wait', 'progress', 'help', 'crosshair', 'move',
                     'not-allowed', 'resize-h', 'resize-v', 'resize-diag', 'zoom-in', 'zoom-out')
    for shape in cursor_shapes:
        for color in ('black', 'white'):
            asset = ROOT / 'assets' / 'cursors' / 'compiled' / color / shape
            assert asset.is_file(), f'Missing compiled Xcursor asset: {color}/{shape}'
            raw = asset.read_bytes()
            assert raw[:4] == b'Xcur', f'Invalid Xcursor magic: {color}/{shape}'
            magic, header_size, version, count = __import__('struct').unpack_from('<4I', raw)
            assert magic == 0x72756358 and version == 0x00010000 and count == 4
            assert header_size == 16
            sizes = [__import__('struct').unpack_from('<3I', raw, 16 + i * 12)[1] for i in range(count)]
            assert sizes == [24, 32, 48, 64], f'Unexpected Xcursor scales for {color}/{shape}'

    for alias in ('left_ptr', 'pointer', 'text', 'wait', 'progress', 'crosshair', 'move',
                  'ew-resize', 'ns-resize', 'nwse-resize', 'nesw-resize', 'zoom-in', 'zoom-out'):
        require(cursor, f'"{alias}"', f'Xcursor alias {alias}')

    # Build/apply both cursor themes without rsvg-convert or xcursorgen.
    with tempfile.TemporaryDirectory(prefix='veyra-cursor-test-') as tmp:
        temp = Path(tmp)
        fakebin = temp / 'bin'
        home = temp / 'home'
        fakebin.mkdir(); home.mkdir()
        xfconf = fakebin / 'xfconf-query'
        xfconf.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
        xfconf.chmod(0o755)
        env = dict(os.environ)
        env['HOME'] = str(home)
        env['PATH'] = str(fakebin) + os.pathsep + env.get('PATH', '')
        applied = subprocess.run([sys.executable, str(ROOT / 'cursorctl.py'), 'apply', 'Veyra-Obsidian', '24'], env=env, capture_output=True, text=True, timeout=30)
        assert applied.returncode == 0, applied.stderr or applied.stdout
        theme_path = home / '.icons/Veyra-Obsidian'
        assert (theme_path / '.veyra-cursor-revision').read_text().strip() == '3'
        for alias in ('left_ptr', 'pointer', 'progress', 'ew-resize', 'zoom-in'):
            generated = theme_path / 'cursors' / alias
            assert generated.is_file() and generated.read_bytes()[:4] == b'Xcur', f'Missing or invalid cursor alias Veyra-Obsidian/{alias}'
        assert not (home / '.local/share/icons/Veyra-Obsidian').exists(), 'Xcursor must be installed in its standard ~/.icons search path'
        pearl = subprocess.run([sys.executable, str(ROOT / 'cursorctl.py'), 'apply', 'Veyra-Pearl', '24'], env=env, capture_output=True, text=True, timeout=30)
        assert pearl.returncode == 0, pearl.stderr or pearl.stdout
        assert (home / '.icons/Veyra-Pearl/.veyra-cursor-revision').read_text().strip() == '3'
        marker = home / '.icons/Veyra-Obsidian/.veyra-cursor-revision'
        marker.write_text('2\n', encoding='utf-8')
        upgraded = subprocess.run([sys.executable, str(ROOT / 'cursorctl.py'), 'apply', 'Veyra-Obsidian', '24'], env=env, capture_output=True, text=True, timeout=30)
        assert upgraded.returncode == 0, upgraded.stderr or upgraded.stdout
        assert marker.read_text().strip() == '3', 'Outdated cursor theme was not rebuilt'

    cursorfx_spec = importlib.util.spec_from_file_location('veyra_cursorfx_test', ROOT / 'cursorfx.py')
    cursorfx = importlib.util.module_from_spec(cursorfx_spec)
    cursorfx_spec.loader.exec_module(cursorfx)
    shake_samples = [(0.00, 0, 0), (0.05, 55, 0), (0.10, 112, 1),
                     (0.15, 54, 0), (0.20, -8, 0), (0.25, 50, 1)]
    modest_shake = [(0.00, 0, 0), (0.06, 42, 0), (0.12, 78, 0),
                    (0.18, 38, 0), (0.24, 2, 0), (0.30, 42, 0)]
    vertical_shake = [(0.00, 0, 0), (0.06, 0, 45), (0.12, 1, 84),
                      (0.18, 0, 42), (0.24, 0, 1), (0.30, 0, 46)]
    steady_samples = [(i * 0.04, i * 18, 0) for i in range(8)]
    assert cursorfx.detect_shake(shake_samples, 24), 'Quick back-and-forth pointer movement should trigger magnification'
    assert cursorfx.detect_shake(modest_shake, 24), 'Ordinary human shake should trigger with a moderate movement'
    assert cursorfx.detect_shake(vertical_shake, 24), 'Vertical shake should also trigger magnification'
    assert not cursorfx.detect_shake(steady_samples, 24), 'Normal one-way pointer movement must not trigger magnification'
    assert cursorfx.POLL_SECONDS >= 0.08, 'Idle pointer polling must stay lightweight'
    assert cursorfx.MOTION_POLL_SECONDS <= 0.02, 'Moving pointer is sampled quickly enough to catch a shake'
    require(cursorfx.__doc__ or '', 'no overlay', 'real cursor magnification instead of pointer overlay')

    for name in ('veyra-aurora-light.jpg', 'veyra-aurora-dawn.jpg', 'veyra-aurora-night.jpg'):
        asset = ROOT / 'assets/wallpapers' / name
        assert asset.is_file() and asset.stat().st_size > 30_000, f'Missing wallpaper asset {name}'
    for svg in (ROOT / 'assets').rglob('*.svg'):
        parsed = ET.parse(svg)
        assert parsed.getroot().tag.endswith('svg')

    install = (ROOT / 'install.sh').read_text(encoding='utf-8')
    for fragment in ('veyra_wallpaper.py', 'veyra_images.py', 'wallpaperctl.py', 'cursorfx.py', 'updatectl.py', 'playerctl', 'veyra_widgets.py', 'veyra_wayland_shell.py', 'labwc', 'alacritty', 'wayland-sessions'):
        require(install, fragment, f'installer {fragment}')
    uninstall = (ROOT / 'uninstall.sh').read_text(encoding='utf-8')
    for fragment in ('wallpaperctl.py', '[c]ursorfx.py shake', 'veyra-wallpaper', 'veyra-images', 'veyra-wayland-shell', 'veyra-wayland-session'):
        require(uninstall, fragment, f'uninstaller {fragment}')
    workflow = (ROOT / '.github/workflows/validate.yml').read_text(encoding='utf-8')
    for fragment in ('wallpaperctl.py', 'veyra_wallpaper.py', 'veyra_images.py', 'veyra_widgets.py', 'veyra_wayland_shell.py', 'veyra-wayland-session', 'desktop-file-validate'):
        require(workflow, fragment, f'CI {fragment}')
    release_workflow = (ROOT / '.github/workflows/publish-release.yml').read_text(encoding='utf-8')
    require(release_workflow, "prerelease: ${{ github.ref_name == 'v0.12.0' }}", 'only the one-time Wayland migration is a preview; future patch releases stay stable for in-app updates')
    assert (ROOT / 'VERSION').read_text().strip() == '0.12.12'

    # 0.12.9 lowers the dock content row slightly while keeping the window edge anchored.
    # Width and height remain unchanged; all dock controls move together.
    shell_source = (ROOT / 'macdock.py').read_text(encoding='utf-8')
    require(shell_source, 'cursor_trail_v01210_disabled', 'one-time migration that disables pointer trails')
    assert '"dock_width_ratio": 0.70' in shell_source
    assert shell_source.count('max_width = min(760') == 2
    assert 'def dock_height(self)' in shell_source
    assert 'round(62 * self.dock_scale_factor())' in shell_source
    assert 'return max(40, min(64, round(62 * self.dock_scale_factor())))' in shell_source
    assert 'music_button.set_size_request(max(220, round(252 * factor)), max(32, round(36 * factor)))' in shell_source
    assert 'dock_layout_v0125_restored' in shell_source
    assert 'dock_width_v0128_migrated' in shell_source
    require(shell_source, 'self.visible_y = self.app.monitor.y + self.app.monitor.height - height', 'dock bottom edge remains flush with monitor')
    require(shell_source, 'self.hidden_y = self.app.monitor.y + self.app.monitor.height - 2', 'dock auto-hide edge remains unchanged')
    require(shell_source, 'row.set_margin_bottom(4)', 'whole dock content row lowered near the bottom edge inside anchored shell')
    require(shell_source, 'if getattr(self, "_fullscreen_suppressed", False):\n            # Ambient/video wallpaper updates can trigger compositor uploads', 'Live Scene pauses during fullscreen games')
    require(shell_source, 'def _apply_cursor_settings_async(self):', 'cursor theme changes do not block GTK')
    require(shell_source, 'self._task_poll_source', 'top-bar poll timer tracked for cleanup')
    close_sources = shell_source.split('def close_control_socket(self):', 1)[1].split('def show_launcher(self):', 1)[0]
    require(close_sources, '"_task_poll_source"', 'top-bar periodic poll is removed on shell shutdown')
    launch_animation = shell_source.split('class LaunchPointerAnimation:', 1)[1].split('\n\nclass MacDockApp:', 1)[0]
    require(launch_animation, 'matched.pulse_launch()', 'launch feedback stays on the dock icon')
    assert 'Gtk.Window' not in launch_animation and 'pointer.get_position' not in launch_animation
    workspace_switcher = shell_source.split('class WorkspaceSwitcher(Gtk.Box):', 1)[1].split('\n\nclass DockIcon', 1)[0]
    require(workspace_switcher, 'group_windows_by_workspace(all_windows, len(spaces)', 'workspace windows grouped in one pass')
    require(workspace_switcher, 'if signature == self._render_signature', 'workspace tree reused while window membership is unchanged')
    require(shell_source, 'cursorfx.log', 'shake-to-locate helper has a diagnostic log')
    require(shell_source, 'self._fullscreen_watch_source = GLib.timeout_add(', 'fullscreen monitor runs continuously')
    require(shell_source, 'else 180,', 'normal fullscreen detection has a short polling interval')
    require(shell_source, 'tempfile.mkstemp(', 'unique atomic shell settings writes')
    assert 'weather_inline_v0124_migrated' in shell_source
    assert 'music_artist_label' not in shell_source
    terminal_source = (ROOT / 'veyra_terminal.py').read_text(encoding='utf-8')
    assert 'set_app_paintable(True)' in terminal_source
    assert 'set_visual(rgba_visual)' in terminal_source
    assert 'rgba("rgba(0,0,0,0)")' in terminal_source
    assert 'window, window.background { background: transparent;' in terminal_source
    for key in ('sun', 'partly', 'cloud', 'fog', 'drizzle', 'rain', 'snow', 'thunder', 'night'):
        assert (ROOT / 'assets/weather' / f'{key}.svg').is_file(), f'Missing weather icon {key}'

    # Exercise wallpaper backup/apply/restore against a fake xfconf, without X11.
    with tempfile.TemporaryDirectory(prefix='veyra-wallpaper-test-') as tmp:
        temp = Path(tmp); fakebin = temp / 'bin'; home = temp / 'home'
        fakebin.mkdir(); home.mkdir()
        xfconf = fakebin / 'xfconf-query'
        xfconf.write_text("#!/bin/sh\nif [ \"$3\" = \"-lv\" ]; then\n echo '/backdrop/screen0/monitor0/workspace0/last-image: /tmp/old-wallpaper.jpg'\n echo '/backdrop/screen0/monitor0/workspace0/image-style: 5'\nfi\nexit 0\n", encoding='utf-8')
        xfdesktop = fakebin / 'xfdesktop'
        xfdesktop.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
        xfconf.chmod(0o755); xfdesktop.chmod(0o755)
        sample = temp / 'new-wallpaper.jpg'; sample.write_bytes(b'fake-image-placeholder')
        env = dict(os.environ); env['HOME'] = str(home); env['PATH'] = str(fakebin) + os.pathsep + env.get('PATH', '')
        apply = subprocess.run([sys.executable, str(ROOT / 'wallpaperctl.py'), 'apply', str(sample)], env=env, capture_output=True, text=True, timeout=10)
        assert apply.returncode == 0, apply.stderr
        backup = json.loads((home / '.config/macdock-glass/wallpaper-backup.json').read_text(encoding='utf-8'))
        assert backup['image']['/backdrop/screen0/monitor0/workspace0/last-image'] == '/tmp/old-wallpaper.jpg'
        restore = subprocess.run([sys.executable, str(ROOT / 'wallpaperctl.py'), 'restore'], env=env, capture_output=True, text=True, timeout=10)
        assert restore.returncode == 0, restore.stderr


    # Exercise selection CSS install/restore using a temporary HOME. Enabling
    # the desktop must retain the rounded selection style; restore removes only
    # Veyra's marked block and keeps user CSS.
    with tempfile.TemporaryDirectory(prefix='veyra-css-test-') as tmp:
        temp = Path(tmp)
        gtk_dir = temp / '.config' / 'gtk-3.0'
        gtk_dir.mkdir(parents=True)
        gtk_file = gtk_dir / 'gtk.css'
        gtk_file.write_text('label { color: red; }\n', encoding='utf-8')
        env = dict(os.environ); env['HOME'] = str(temp)
        test_script = (
            "import importlib.util; from pathlib import Path; "
            f"spec=importlib.util.spec_from_file_location('desktopctl_test', {str(ROOT / 'desktopctl.py')!r}); "
            "mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); "
            "mod.install_selection_style(); text=mod.GTK_CSS.read_text(); "
            "assert mod.GTK_MARKER_START in text and 'label { color: red; }' in text; "
            "mod.install_selection_style(); text=mod.GTK_CSS.read_text(); "
            "assert text.count(mod.GTK_MARKER_START)==1; "
            "mod.restore_selection_style(); text=mod.GTK_CSS.read_text(); "
            "assert mod.GTK_MARKER_START not in text and 'label { color: red; }' in text"
        )
        css_test = subprocess.run([sys.executable, '-c', test_script], env=env, capture_output=True, text=True, timeout=10)
        assert css_test.returncode == 0, css_test.stderr

    # Exercise shell/Forge/Wallpaper settings writers under concurrent writes.
    # The companion applications share one settings file; unique temp names and
    # atomic replace must keep the final JSON parseable and leave no staging files.
    def extract_function(source_path: Path, function_name: str, namespace: dict):
        tree = ast.parse(source_path.read_text(encoding='utf-8'), filename=str(source_path))
        node = next(item for item in tree.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == function_name)
        module = ast.Module(body=[node], type_ignores=[])
        exec(compile(module, str(source_path), 'exec'), namespace)
        return namespace[function_name]

    with tempfile.TemporaryDirectory(prefix='veyra-atomic-settings-') as tmp:
        temp_root = Path(tmp)
        writers = [
            (ROOT / 'macdock.py', 'save_json', {'Path': Path, 'Any': typing.Any, 'json': json, 'os': os, 'tempfile': tempfile}, 'shell'),
            (ROOT / 'veyra_forge.py', 'save_settings', {'Path': Path, 'Any': typing.Any, 'json': json, 'os': os, 'tempfile': tempfile}, 'forge'),
            (ROOT / 'veyra_wallpaper.py', 'save_settings', {'Path': Path, 'json': json, 'os': os, 'tempfile': tempfile, 'socket': socket}, 'wallpaper'),
        ]
        for source_path, function_name, namespace, label in writers:
            config_dir = temp_root / label / '.config'
            settings_file = config_dir / 'settings.json'
            namespace['CONFIG_DIR'] = config_dir
            namespace['SETTINGS_FILE'] = settings_file
            namespace['CONTROL_SOCKET'] = temp_root / 'missing-control.sock'
            writer = extract_function(source_path, function_name, namespace)
            failures = []
            def write_one(index):
                try:
                    payload = {'writer': index, 'label': label, 'value': 'x' * 2048}
                    if function_name == 'save_json':
                        writer(settings_file, payload)
                    else:
                        writer(payload)
                except Exception as exc:
                    failures.append(exc)
            threads = [threading.Thread(target=write_one, args=(index,)) for index in range(18)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=5)
            assert not any(thread.is_alive() for thread in threads), f'{label} settings writes hung'
            assert not failures, f'{label} settings write failed: {failures}'
            saved = json.loads(settings_file.read_text(encoding='utf-8'))
            assert saved['label'] == label and isinstance(saved['writer'], int)
            assert not list(config_dir.glob('.settings.*.tmp')), f'{label} left temporary files behind'

    release_version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    print(f'Veyra Desktop {release_version} static smoke tests: PASS')

if __name__ == '__main__':
    main()
