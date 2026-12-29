#!/usr/bin/env python3
"""Veyra Wallpaper — safe XFCE wallpaper picker and low-power live scenes.

XFCE owns the desktop window and receives all mouse input. Veyra changes only
xfconf wallpaper paths; video files are sampled to a low-rate frame sequence
rather than creating a fullscreen overlay that could block desktop clicks.
"""
from __future__ import annotations
import json, os, shutil, subprocess, sys, threading, time, socket, hashlib, tempfile
from pathlib import Path
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf

APP_DIR = Path(__file__).resolve().parent
CONFIG_DIR = Path.home() / '.config' / 'macdock-glass'
SETTINGS_FILE = CONFIG_DIR / 'settings.json'
CACHE_DIR = Path.home() / '.cache' / 'veyra-shell' / 'video-wallpapers'
WALLPAPER_CTL = APP_DIR / 'wallpaperctl.py'
CONTROL_SOCKET = Path.home() / '.cache' / 'macdock-glass' / 'control.sock'
BUNDLED = [
    ('Aurora Light', APP_DIR / 'assets/wallpapers/veyra-aurora-light.jpg'),
    ('Aurora Dawn', APP_DIR / 'assets/wallpapers/veyra-aurora-dawn.jpg'),
    ('Aurora Night', APP_DIR / 'assets/wallpapers/veyra-aurora-night.jpg'),
]


def load_settings():
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(data):
    """Atomically write shared settings using a unique staging file."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix='.settings.', suffix='.tmp', dir=str(CONFIG_DIR))
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, SETTINGS_FILE)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        sock.settimeout(.2)
        sock.sendto(b'reload-settings', str(CONTROL_SOCKET))
        sock.close()
    except OSError:
        pass


def call_wallpaper(path: Path) -> bool:
    try:
        result = subprocess.run([sys.executable, str(WALLPAPER_CTL), 'apply', str(path)],
                                capture_output=True, text=True, timeout=12, check=False)
        if result.returncode != 0:
            print((result.stderr or result.stdout)[-1200:], file=sys.stderr)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class VeyraWallpaper(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Veyra Wallpaper')
        self.set_default_size(820, 590)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name('veyra-wallpaper')
        self.settings = load_settings()
        current = Path(str(self.settings.get('wallpaper_file') or BUNDLED[0][1])).expanduser()
        if self.settings.get('wallpaper_mode') == 'video':
            frames = self.settings.get('wallpaper_playlist', [])
            if frames:
                current = Path(str(frames[int(self.settings.get('wallpaper_index', 0)) % len(frames)]))
        self.current_path = current
        self._building_video = False
        self._build()
        self._update_preview()

    def _build(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title('Veyra Wallpaper')
        header.set_subtitle('Aurora · tapety i sceny')
        self.set_titlebar(header)
        open_folder = Gtk.Button.new_from_icon_name('folder-open-symbolic', Gtk.IconSize.BUTTON)
        open_folder.set_tooltip_text('Otwórz folder Obrazy')
        open_folder.connect('clicked', lambda *_: subprocess.Popen(['xdg-open', str((Path.home() / 'Obrazy') if (Path.home() / 'Obrazy').is_dir() else (Path.home() / 'Pictures'))]))
        header.pack_end(open_folder)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        body.set_margin_top(18); body.set_margin_bottom(18); body.set_margin_start(18); body.set_margin_end(18)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        left.set_size_request(300, -1)
        title = Gtk.Label(label='Wybierz swoją przestrzeń', xalign=0)
        title.get_style_context().add_class('wall-title')
        left.pack_start(title, False, False, 0)
        subtitle = Gtk.Label(label='Autorska tapeta Veyra z delikatnymi, zmieniającymi się wariantami światła.', xalign=0, wrap=True)
        subtitle.get_style_context().add_class('wall-subtitle')
        left.pack_start(subtitle, False, False, 4)
        self.theme_buttons = []
        for name, path in BUNDLED:
            button = Gtk.Button(label=name)
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class('wall-choice')
            button.connect('clicked', self._select_bundled, path)
            left.pack_start(button, False, False, 0)
            self.theme_buttons.append(button)
        left.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 8)
        choose_image = Gtk.Button(label='＋  Wybierz zdjęcie z plików')
        choose_image.connect('clicked', lambda *_: self._choose_file(False))
        left.pack_start(choose_image, False, False, 0)
        choose_video = Gtk.Button(label='▶  Użyj nagrania jako Live Wallpaper')
        choose_video.connect('clicked', lambda *_: self._choose_file(True))
        left.pack_start(choose_video, False, False, 0)
        self.live_toggle = Gtk.CheckButton(label='Włącz Live Scene')
        self.live_toggle.set_active(self.settings.get('wallpaper_mode', 'ambient') in ('ambient', 'video'))
        self.live_toggle.connect('toggled', self._live_toggled)
        left.pack_start(self.live_toggle, False, False, 8)
        live_note = Gtk.Label(label='Ambient zmienia wariant tapety co 12 minut. Wideo jest odtwarzane jako lekki pokaz klatek co 2–12 sekund w zależności od długości nagrania — bez pełnoekranowej nakładki przechwytującej kliknięcia.', xalign=0, wrap=True)
        live_note.get_style_context().add_class('wall-subtitle')
        left.pack_start(live_note, False, False, 0)
        self.status = Gtk.Label(label='', xalign=0, wrap=True)
        self.status.get_style_context().add_class('wall-status')
        left.pack_end(self.status, False, False, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.preview = Gtk.Image()
        self.preview.set_size_request(450, 253)
        self.preview.set_halign(Gtk.Align.CENTER)
        preview_frame = Gtk.Frame()
        preview_frame.set_shadow_type(Gtk.ShadowType.NONE)
        preview_frame.add(self.preview)
        right.pack_start(preview_frame, False, False, 0)
        self.path_label = Gtk.Label(label='', xalign=0, wrap=True)
        self.path_label.get_style_context().add_class('wall-subtitle')
        right.pack_start(self.path_label, False, False, 0)
        hud = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hud.get_style_context().add_class('wall-hud-card')
        hud_title = Gtk.Label(label='Podgląd warstwy pulpitu', xalign=0)
        hud_title.get_style_context().add_class('wall-title')
        hud.pack_start(hud_title, False, False, 0)
        hud_top = Gtk.Label(label='☀  18°  ·  Twoja okolica                         NIEDZ.  12:45', xalign=0)
        hud.pack_start(hud_top, False, False, 0)
        hud_bottom = Gtk.Label(label='GPU  24%   ▰▰▰▱▱     VRAM  3.2 GB', xalign=0)
        hud.pack_start(hud_bottom, False, False, 0)
        hud_note = Gtk.Label(label='Pogoda i zegar są na górnym pasku Veyra, a monitor GPU na dole docka. Wartości w podglądzie są przykładowe.', xalign=0, wrap=True)
        hud_note.get_style_context().add_class('wall-subtitle')
        hud.pack_start(hud_note, False, False, 0)
        right.pack_start(hud, True, True, 8)
        body.pack_start(left, False, False, 0)
        body.pack_start(right, True, True, 0)
        root.pack_start(body, True, True, 0)
        self.add(root)

        css = Gtk.CssProvider()
        css.load_from_data(b"""
        window { background: #101a2b; color: #ecf3ff; }
        headerbar { background: #17243a; color: #eff5ff; border: 0; }
        .wall-title { font-family: 'Inter'; font-size: 15px; font-weight: 700; color: #f3f7ff; }
        .wall-subtitle { color: #a9bad1; font-size: 10px; }
        .wall-status { color: #b8d5fa; font-size: 10px; }
        button.wall-choice, button { background: #223550; color: #ecf3ff; border: 1px solid rgba(255,255,255,.09); border-radius: 10px; padding: 8px; }
        button:hover { background: #304d73; }
        .wall-hud-card { background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.10); border-radius: 16px; padding: 14px; }
        """)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _update_preview(self):
        path = self.current_path
        self.path_label.set_text(str(path))
        if path.is_file():
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 640, 360, True)
                self.preview.set_from_pixbuf(pixbuf)
            except Exception:
                self.preview.set_from_icon_name('image-x-generic', Gtk.IconSize.DIALOG)
        else:
            self.preview.set_from_icon_name('image-x-generic', Gtk.IconSize.DIALOG)

    def _select_bundled(self, _button, path):
        self.current_path = Path(path)
        self.settings['wallpaper_mode'] = 'ambient'
        self.settings['wallpaper_v080_initialized'] = True
        self.settings['wallpaper_enabled'] = True
        self.settings['wallpaper_file'] = str(self.current_path)
        self.settings['wallpaper_playlist'] = [str(p) for _, p in BUNDLED]
        self.settings['wallpaper_index'] = [str(p) for _, p in BUNDLED].index(str(self.current_path))
        self.live_toggle.set_active(True)
        save_settings(self.settings)
        self._apply_current()
        self._update_preview()

    def _apply_current(self):
        if not self.current_path.is_file():
            self.status.set_text('Nie znaleziono pliku tapety.')
            return
        if call_wallpaper(self.current_path):
            self.status.set_text('Tapeta została ustawiona. Pulpit nadal obsługuje xfdesktop.')
        else:
            self.status.set_text('Nie udało się ustawić tapety. Sprawdź xfconf i xfdesktop.')

    def _choose_file(self, video: bool):
        dialog = Gtk.FileChooserDialog(title='Wybierz nagranie' if video else 'Wybierz zdjęcie',
                                       transient_for=self, action=Gtk.FileChooserAction.OPEN)
        dialog.add_button('Anuluj', Gtk.ResponseType.CANCEL)
        dialog.add_button('Wybierz', Gtk.ResponseType.OK)
        filt = Gtk.FileFilter()
        filt.set_name('Pliki wideo' if video else 'Obrazy')
        patterns = ['*.mp4', '*.mkv', '*.webm', '*.mov', '*.avi'] if video else ['*.png', '*.jpg', '*.jpeg', '*.webp', '*.bmp']
        for pattern in patterns: filt.add_pattern(pattern)
        dialog.add_filter(filt)
        if dialog.run() == Gtk.ResponseType.OK:
            path = Path(dialog.get_filename()).expanduser().resolve()
            dialog.destroy()
            if video:
                self._extract_video(path)
            else:
                self.current_path = path
                self.settings.update({'wallpaper_mode': 'static', 'wallpaper_v080_initialized': True, 'wallpaper_enabled': True, 'wallpaper_file': str(path), 'wallpaper_playlist': []})
                self.live_toggle.set_active(False)
                save_settings(self.settings)
                self._apply_current(); self._update_preview()
            return
        dialog.destroy()

    def _extract_video(self, video: Path):
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg:
            self.status.set_text('Brak ffmpeg. Zainstaluj: sudo apt install ffmpeg')
            return
        self.status.set_text('Przygotowuję lekkie klatki z nagrania…')
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha256(f'{video}:{video.stat().st_mtime_ns}'.encode()).hexdigest()[:20]
        destination = CACHE_DIR / key
        destination.mkdir(parents=True, exist_ok=True)
        self._building_video = True
        def worker():
            duration = None
            try:
                ffprobe = shutil.which('ffprobe')
                if ffprobe:
                    probe = subprocess.run([ffprobe, '-v', 'error', '-show_entries', 'format=duration',
                                            '-of', 'default=noprint_wrappers=1:nokey=1', str(video)],
                                           capture_output=True, text=True, timeout=10, check=False)
                    if probe.returncode == 0:
                        try:
                            duration = float(probe.stdout.strip())
                        except ValueError:
                            duration = None
                if not duration or duration <= 0:
                    duration = 192.0
                sample_rate = max(0.02, min(1.0, 24.0 / duration))
                frame_interval = max(2, min(12, duration / 24.0))
                vf = f'fps={sample_rate:.6f},scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2'
                result = subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(video),
                                         '-vf', vf, '-frames:v', '24', '-q:v', '5', str(destination / 'frame_%02d.jpg')],
                                        capture_output=True, text=True, timeout=180, check=False)
                frames = sorted(destination.glob('frame_*.jpg')) if result.returncode == 0 else []
                error = result.stderr[-500:]
            except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
                frames = []; error = str(exc); frame_interval = 8.0
            GLib.idle_add(self._video_ready, video, frames, error, frame_interval)
        threading.Thread(target=worker, daemon=True, name='VeyraVideoWallpaper').start()

    def _video_ready(self, video, frames, error, frame_interval=8.0):
        self._building_video = False
        if not frames:
            self.status.set_text('Nie udało się przygotować klatek wideo: ' + (error or 'brak klatek'))
            return False
        self.settings.update({'wallpaper_mode': 'video', 'wallpaper_v080_initialized': True, 'wallpaper_enabled': True, 'wallpaper_file': str(video),
                              'wallpaper_playlist': [str(p) for p in frames], 'wallpaper_index': 0,
                              'wallpaper_video_interval_seconds': int(round(frame_interval))})
        self.current_path = frames[0]
        self.live_toggle.set_active(True)
        save_settings(self.settings)
        self._apply_current(); self._update_preview()
        self.status.set_text(f'Gotowe: {len(frames)} klatek z całego nagrania. Zmiana co około {frame_interval:.0f} s (tryb oszczędny).')
        return False

    def _live_toggled(self, button):
        enabled = button.get_active()
        if enabled and self.settings.get('wallpaper_mode') not in ('video', 'ambient'):
            self.settings['wallpaper_mode'] = 'ambient'
            self.settings['wallpaper_enabled'] = True
            self.settings['wallpaper_playlist'] = [str(p) for _, p in BUNDLED]
            self.settings['wallpaper_index'] = 0
            self.current_path = Path(BUNDLED[0][1])
            self.settings['wallpaper_file'] = str(self.current_path)
            self._apply_current(); self._update_preview()
        elif not enabled:
            self.settings['wallpaper_mode'] = 'static'
            self.settings['wallpaper_v080_initialized'] = True
            self.settings['wallpaper_enabled'] = False
            self.settings['wallpaper_file'] = str(self.current_path)
            self.settings['wallpaper_playlist'] = []
        save_settings(self.settings)
        self.status.set_text('Live Scene włączona.' if enabled else 'Ustawiono tapetę statyczną.')


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='org.veyra.Wallpaper')
    def do_activate(self):
        window = VeyraWallpaper(self)
        window.show_all()


def main():
    app = App()
    return app.run(sys.argv)

if __name__ == '__main__':
    raise SystemExit(main())
