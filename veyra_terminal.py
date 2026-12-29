#!/usr/bin/env python3
"""Veyra Terminal — a lightweight transparent VTE-based GTK3 terminal."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gtk, Gdk, GLib, Vte, Pango

APP_NAME = "Veyra Terminal"

CSS = r"""
* { font-family: "Inter", "Noto Sans", sans-serif; }
window, window.background { background: transparent; background-color: rgba(0,0,0,0); color: #e8edf5; }
headerbar { background: transparent; background-color: rgba(0,0,0,0); border: 0; min-height: 36px; box-shadow: none; }
headerbar .title { color: #f4f7fc; font-weight: 700; }
button { background: transparent; color: #eaf0fa; border: 0; border-radius: 7px; padding: 3px 6px; }
button:hover { background: rgba(255,255,255,.12); }
notebook { background: transparent; background-color: rgba(0,0,0,0); }
notebook header { background: transparent; background-color: rgba(0,0,0,0); }
notebook tab { padding: 4px 10px; background: transparent; }
vte-terminal, .veyra-terminal-page { background: transparent; background-color: rgba(0,0,0,0); }
"""


def rgba(value: str) -> Gdk.RGBA:
    color = Gdk.RGBA()
    color.parse(value)
    return color


class VeyraTerminal(Gtk.Window):
    def __init__(self, working_directory: str | None = None):
        super().__init__(title=APP_NAME)
        self.set_app_paintable(True)
        screen = Gdk.Screen.get_default()
        if screen is not None:
            rgba_visual = screen.get_rgba_visual()
            if rgba_visual is not None:
                self.set_visual(rgba_visual)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.set_default_size(940, 620)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("veyra-terminal")
        self.cwd = Path(working_directory or Path.home()).expanduser()
        if not self.cwd.is_dir():
            self.cwd = Path.home()
        self._build()
        self._new_tab()
        self.connect("key-press-event", self._key_press)

    def _build(self):
        header = Gtk.HeaderBar()
        header.set_title("Veyra Terminal")
        header.set_subtitle(str(self.cwd))
        header.set_show_close_button(True)
        new_tab = Gtk.Button.new_from_icon_name("tab-new-symbolic", Gtk.IconSize.BUTTON)
        new_tab.set_tooltip_text("Nowa karta · Ctrl+Shift+T")
        new_tab.connect("clicked", lambda *_: self._new_tab())
        header.pack_start(new_tab)
        copy = Gtk.Button.new_from_icon_name("edit-copy-symbolic", Gtk.IconSize.BUTTON)
        copy.set_tooltip_text("Kopiuj · Ctrl+Shift+C")
        copy.connect("clicked", lambda *_: self._active_terminal().copy_clipboard() if self._active_terminal() else None)
        header.pack_end(copy)
        paste = Gtk.Button.new_from_icon_name("edit-paste-symbolic", Gtk.IconSize.BUTTON)
        paste.set_tooltip_text("Wklej · Ctrl+Shift+V")
        paste.connect("clicked", lambda *_: self._active_terminal().paste_clipboard() if self._active_terminal() else None)
        header.pack_end(paste)
        self.set_titlebar(header)
        self.header = header
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.set_show_border(False)
        self.notebook.connect("switch-page", self._tab_switched)
        self.add(self.notebook)

    def _active_terminal(self):
        page = self.notebook.get_nth_page(self.notebook.get_current_page())
        return getattr(page, "terminal", None) if page else None

    def _new_tab(self):
        terminal = Vte.Terminal()
        terminal.set_scrollback_lines(20000)
        terminal.set_audible_bell(False)
        terminal.set_mouse_autohide(True)
        terminal.set_scroll_on_output(False)
        terminal.set_scroll_on_keystroke(True)
        terminal.set_font(Pango.FontDescription("JetBrains Mono 10"))
        terminal.set_colors(rgba("#d9e2f2"), rgba("rgba(0,0,0,0)"), [
            rgba("#1b2433"), rgba("#d95f59"), rgba("#8ccf8c"), rgba("#e5c07b"),
            rgba("#75a7e8"), rgba("#c792ea"), rgba("#67c7c1"), rgba("#e5eaf2"),
            rgba("#566176"), rgba("#f07178"), rgba("#a6e3a1"), rgba("#ffcb6b"),
            rgba("#82aaff"), rgba("#c792ea"), rgba("#89ddff"), rgba("#ffffff"),
        ])
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        page.get_style_context().add_class("veyra-terminal-page")
        page.terminal = terminal
        page.pack_start(terminal, True, True, 0)
        terminal.connect("child-exited", self._child_exited)
        terminal.connect("window-title-changed", self._terminal_title_changed)
        label = Gtk.Label(label=f"Terminal {self.notebook.get_n_pages() + 1}")
        page_num = self.notebook.append_page(page, label)
        self.notebook.set_current_page(page_num)
        page.show_all()
        shell = os.environ.get("SHELL", "/bin/bash")
        env = [f"{key}={value}" for key, value in os.environ.items()]
        try:
            terminal.spawn_async(
                Vte.PtyFlags.DEFAULT,
                str(self.cwd),
                [shell, "-l"],
                env,
                GLib.SpawnFlags.DEFAULT,
                None,
                -1,
                None,
                self._spawned,
                None,
            )
        except Exception as exc:
            terminal.feed_child(f"Veyra Terminal: nie udało się uruchomić powłoki: {exc}\r\n".encode("utf-8"))
        terminal.grab_focus()

    def _spawned(self, _terminal, _pid, error, _data):
        if error:
            print(f"Veyra Terminal: spawn failed: {error}", file=sys.stderr)

    def _child_exited(self, terminal, _status):
        # `feed` adds the status line to the terminal display; feed_child would
        # try to send bytes to a process that has already exited.
        terminal.feed(b"\r\n[Proces powloki zakonczyl dzialanie. Zamknij karte lub otworz nowa.]\r\n")

    def _terminal_title_changed(self, terminal):
        try:
            page = terminal.get_parent()
            page_num = self.notebook.page_num(page)
            if page_num >= 0:
                title = (terminal.get_window_title() or f"Terminal {page_num + 1}")[:28]
                self.notebook.set_tab_label_text(page, title)
        except Exception:
            pass

    def _tab_switched(self, _notebook, page, _page_num):
        terminal = getattr(page, "terminal", None)
        if terminal:
            self.header.set_subtitle(terminal.get_current_directory_uri() or str(self.cwd))
            terminal.grab_focus()

    def _close_current_tab(self):
        page_num = self.notebook.get_current_page()
        if self.notebook.get_n_pages() <= 1:
            self.destroy()
            return
        page = self.notebook.get_nth_page(page_num)
        terminal = getattr(page, "terminal", None)
        if terminal:
            try:
                terminal.feed_child(b"\x03")
            except Exception:
                pass
        self.notebook.remove_page(page_num)

    def _key_press(self, _widget, event):
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        ctrl_shift = state & Gdk.ModifierType.CONTROL_MASK and state & Gdk.ModifierType.SHIFT_MASK
        if ctrl_shift and event.keyval in (Gdk.KEY_T, Gdk.KEY_t):
            self._new_tab(); return True
        if ctrl_shift and event.keyval in (Gdk.KEY_W, Gdk.KEY_w):
            self._close_current_tab(); return True
        if ctrl_shift and event.keyval in (Gdk.KEY_C, Gdk.KEY_c):
            terminal = self._active_terminal()
            if terminal: terminal.copy_clipboard()
            return True
        if ctrl_shift and event.keyval in (Gdk.KEY_V, Gdk.KEY_v):
            terminal = self._active_terminal()
            if terminal: terminal.paste_clipboard()
            return True
        return False


def main() -> int:
    cwd = None
    args = sys.argv[1:]
    if "--working-directory" in args:
        try:
            index = args.index("--working-directory")
            cwd = args[index + 1]
        except IndexError:
            pass
    try:
        window = VeyraTerminal(cwd)
    except (ImportError, ValueError) as exc:
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                   text="Nie można uruchomić Veyra Terminal")
        dialog.format_secondary_text(f"Brakuje biblioteki VTE. Zainstaluj pakiet gir1.2-vte-2.91.\n{exc}")
        dialog.run(); dialog.destroy()
        return 1
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
