#!/usr/bin/env python3
"""Veyra Images — lightweight GTK image viewer for common formats."""
from __future__ import annotations
import os, sys
from pathlib import Path
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio

SUPPORTED = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif', '.tif', '.tiff'}

class VeyraImages(Gtk.Window):
    def __init__(self, path: str | None = None):
        super().__init__(title='Veyra Images')
        self.set_default_size(1100, 760)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name('veyra-images')
        self.path: Path | None = None
        self.pixbuf: GdkPixbuf.Pixbuf | None = None
        self.zoom = 1.0
        self.fit_mode = True
        self._build()
        if path:
            if str(path).startswith('file://'):
                uri_path = Gio.File.new_for_uri(str(path)).get_path()
                if uri_path:
                    self.open_path(Path(uri_path))
            else:
                self.open_path(Path(path).expanduser())

    def _build(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title('Veyra Images')
        header.set_subtitle('Przeglądarka obrazów')
        self.set_titlebar(header)
        actions = [('Otwórz', self.choose), ('−', self.zoom_out), ('Dopasuj', self.fit), ('+', self.zoom_in), ('⤾', self.rotate_left), ('⤿', self.rotate_right)]
        for label, callback in actions:
            button = Gtk.Button(label=label)
            button.connect('clicked', lambda *_a, cb=callback: cb())
            header.pack_start(button)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_hexpand(True); self.scroller.set_vexpand(True)
        self.scroller.set_overlay_scrolling(False)
        self.image = Gtk.Image()
        self.image.set_halign(Gtk.Align.CENTER); self.image.set_valign(Gtk.Align.CENTER)
        self.scroller.add_with_viewport(self.image)
        self.scroller.connect('size-allocate', self._on_scroller_resize)
        root.pack_start(self.scroller, True, True, 0)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.set_margin_start(12); footer.set_margin_end(12); footer.set_margin_top(7); footer.set_margin_bottom(7)
        self.filename = Gtk.Label(label='Otwórz obraz, aby rozpocząć.', xalign=0)
        self.filename.set_ellipsize(3)
        self.dimensions = Gtk.Label(label='')
        footer.pack_start(self.filename, True, True, 0)
        footer.pack_end(self.dimensions, False, False, 0)
        root.pack_start(footer, False, False, 0)
        self.add(root)
        self.connect('key-press-event', self._key)
        self.show_all()

    def choose(self):
        dialog = Gtk.FileChooserDialog(title='Otwórz obraz', transient_for=self, action=Gtk.FileChooserAction.OPEN)
        dialog.add_button('Anuluj', Gtk.ResponseType.CANCEL); dialog.add_button('Otwórz', Gtk.ResponseType.OK)
        filt = Gtk.FileFilter(); filt.set_name('Obrazy')
        for ext in sorted(SUPPORTED): filt.add_pattern('*' + ext)
        dialog.add_filter(filt)
        if dialog.run() == Gtk.ResponseType.OK:
            name = dialog.get_filename(); dialog.destroy(); self.open_path(Path(name)); return
        dialog.destroy()

    def open_path(self, path: Path):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED:
            self._error('Nieobsługiwany format obrazu.'); return
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file(str(path))
        except Exception as exc:
            self._error(f'Nie można otworzyć obrazu: {exc}'); return
        self.path = path; self.pixbuf = pix; self.zoom = 1.0; self.fit_mode = True
        self.set_title(f'{path.name} — Veyra Images')
        self.filename.set_text(path.name)
        self.dimensions.set_text(f'{pix.get_width()} × {pix.get_height()} px')
        self.fit()

    def _on_scroller_resize(self, _widget, _allocation):
        if self.pixbuf and self.fit_mode:
            self._render()

    def _render(self):
        if not self.pixbuf: return
        width, height = self.pixbuf.get_width(), self.pixbuf.get_height()
        if self.fit_mode:
            alloc = self.scroller.get_allocation()
            max_w = max(100, alloc.width - 30); max_h = max(100, alloc.height - 30)
            factor = min(max_w / width, max_h / height, 1.0)
        else:
            factor = self.zoom
        target_w = max(1, int(width * factor)); target_h = max(1, int(height * factor))
        scaled = self.pixbuf.scale_simple(target_w, target_h, GdkPixbuf.InterpType.BILINEAR)
        if scaled: self.image.set_from_pixbuf(scaled)

    def fit(self):
        self.fit_mode = True; self.zoom = 1.0; self._render()

    def zoom_in(self):
        if self.pixbuf:
            self.fit_mode = False; self.zoom = min(5.0, self.zoom * 1.2); self._render()

    def zoom_out(self):
        if self.pixbuf:
            self.fit_mode = False; self.zoom = max(.1, self.zoom / 1.2); self._render()

    def rotate_left(self): self._rotate(GdkPixbuf.PixbufRotation.COUNTERCLOCKWISE)
    def rotate_right(self): self._rotate(GdkPixbuf.PixbufRotation.CLOCKWISE)

    def _rotate(self, direction):
        if self.pixbuf:
            self.pixbuf = self.pixbuf.rotate_simple(direction)
            self.fit_mode = True; self._render()

    def _key(self, _widget, event):
        if event.keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add): self.zoom_in(); return True
        if event.keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract): self.zoom_out(); return True
        if event.keyval in (Gdk.KEY_0, Gdk.KEY_KP_0): self.fit(); return True
        if event.keyval in (Gdk.KEY_o, Gdk.KEY_O) and event.state & Gdk.ModifierType.CONTROL_MASK: self.choose(); return True
        return False

    def _error(self, text):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE, text='Veyra Images')
        dialog.format_secondary_text(text); dialog.run(); dialog.destroy()


def main():
    path = next((arg for arg in sys.argv[1:] if not arg.startswith('-')), None)
    win = VeyraImages(path)
    win.connect('destroy', Gtk.main_quit)
    Gtk.main()
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
