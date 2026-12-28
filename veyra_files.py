#!/usr/bin/env python3
"""Veyra Files — a lightweight GTK3 file manager for Veyra Shell."""
from __future__ import annotations

import os
import subprocess
import sys
import mimetypes
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse, unquote
import json

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, Gio, GLib, GdkPixbuf

def _new_modal_dialog(title: str, parent):
    dialog = Gtk.Dialog()
    dialog.set_title(title)
    if parent is not None:
        dialog.set_transient_for(parent)
    dialog.set_modal(True)
    return dialog


APP_NAME = "Veyra Files"
ASSET_DIR = Path(__file__).resolve().parent / "assets" / "files"
CONFIG_FILE = Path.home() / ".config" / "macdock-glass" / "settings.json"
ICON_THEME = None
COLUMNS = {"icon": 0, "name": 1, "size": 2, "modified": 3, "path": 4, "is_dir": 5}

CSS = r"""
* { font-family: "Inter", "Noto Sans", sans-serif; }
window, window.background { background: #f4f6fa; color: #202b3d; }
headerbar { background: linear-gradient(to bottom, #ffffff, #edf1f7); border: 0; box-shadow: 0 1px 5px rgba(20,35,58,.12); min-height: 48px; }
headerbar .title { color: #1d2b40; font-weight: 700; }
button { border-radius: 9px; }
button:hover { background: rgba(91,131,190,.13); }
entry { border-radius: 9px; padding: 7px 10px; }
treeview { background: #fbfcfe; color: #243248; }
treeview.view:selected { background: rgba(87,132,195,.22); color: #17243a; }
treeview.view:hover { background: rgba(87,132,195,.07); }
#veyra-places { background: rgba(86,112,150,.055); border-right: 1px solid rgba(86,112,150,.13); }
.place-button { background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 6px 8px; color: inherit; }
.place-button:hover { background: rgba(87,132,195,.12); border-color: rgba(87,132,195,.13); }
.statusbar { color: #66758b; font-size: 10px; padding: 5px 10px; }
"""


def setup_icon_theme() -> None:
    global ICON_THEME
    try:
        settings = json.loads(CONFIG_FILE.read_text(encoding="utf-8")) if CONFIG_FILE.exists() else {}
        selected = settings.get("icon_theme", "system") if isinstance(settings, dict) else "system"
        theme = Gtk.IconTheme.new()
        theme.set_screen(Gdk.Screen.get_default())
        theme.set_custom_theme("Papirus" if selected == "Papirus" else None)
        ICON_THEME = theme
    except Exception:
        ICON_THEME = Gtk.IconTheme.get_default()


def add_css() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS.encode("utf-8"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


def format_size(value: int) -> str:
    size = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return "—"


def icon_for(path: Path, size: int = 18):
    """Use Veyra's own high-resolution SVG artwork for common files and folders."""
    custom_name = None
    if path.is_dir():
        name = path.name.casefold()
        folder_map = {
            "documents": "veyra-folder-documents", "dokumenty": "veyra-folder-documents",
            "downloads": "veyra-folder-downloads", "pobrane": "veyra-folder-downloads",
            "pictures": "veyra-folder-pictures", "obrazki": "veyra-folder-pictures", "obrazy": "veyra-folder-pictures",
            "music": "veyra-folder-music", "muzyka": "veyra-folder-music",
            "videos": "veyra-folder-videos", "wideo": "veyra-folder-videos", "filmy": "veyra-folder-videos",
            "projects": "veyra-folder-projects", "projekty": "veyra-folder-projects",
        }
        custom_name = folder_map.get(name, "veyra-folder")
    else:
        mime, _ = mimetypes.guess_type(str(path))
        if mime and mime.startswith("image/"):
            custom_name = "veyra-file-image"
        elif mime and mime.startswith("audio/"):
            custom_name = "veyra-file-audio"
        elif mime and mime.startswith("video/"):
            custom_name = "veyra-file-video"
        elif mime == "application/pdf":
            custom_name = "veyra-file-pdf"
        elif mime and (mime.startswith("text/") or mime in {"application/json", "application/xml"}):
            custom_name = "veyra-file-text"
        elif mime and ("zip" in mime or "tar" in mime or "compressed" in mime):
            custom_name = "veyra-file-archive"
        elif path.suffix.casefold() in {".py", ".js", ".ts", ".html", ".css", ".rs", ".c", ".cpp", ".sh"}:
            custom_name = "veyra-file-code"
    if custom_name:
        custom_path = ASSET_DIR / f"{custom_name}.svg"
        try:
            if custom_path.exists():
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(custom_path), size, size, True)
        except Exception:
            pass
    theme = ICON_THEME or Gtk.IconTheme.get_default()
    if path.is_dir():
        names = ("folder", "folder-symbolic", "inode-directory")
    else:
        names = ("application-x-generic", "text-x-generic", "unknown")
    for name in names:
        try:
            info = theme.lookup_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
            if info:
                return info.load_icon()
        except Exception:
            pass
    return None


class VeyraFiles(Gtk.Window):
    def __init__(self, initial_path: str | None = None):
        super().__init__(title=APP_NAME)
        add_css()
        setup_icon_theme()
        self.set_default_size(1040, 680)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("veyra-files")
        self.history: list[Path] = []
        self.history_index = -1
        self.current_path = Path.home()
        self.show_hidden = False
        self._build()
        self.navigate(Path(initial_path).expanduser() if initial_path else Path.home(), record=True)
        self.connect("key-press-event", self._key_press)

    def _build(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("Veyra Files")
        header.set_subtitle("Menedżer plików")
        self.set_titlebar(header)

        self.back_button = Gtk.Button.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.BUTTON)
        self.back_button.set_tooltip_text("Wstecz")
        self.back_button.connect("clicked", lambda *_: self.go_back())
        header.pack_start(self.back_button)
        self.forward_button = Gtk.Button.new_from_icon_name("go-next-symbolic", Gtk.IconSize.BUTTON)
        self.forward_button.set_tooltip_text("Dalej")
        self.forward_button.connect("clicked", lambda *_: self.go_forward())
        header.pack_start(self.forward_button)
        up = Gtk.Button.new_from_icon_name("go-up-symbolic", Gtk.IconSize.BUTTON)
        up.set_tooltip_text("Katalog nadrzędny")
        up.connect("clicked", lambda *_: self.navigate(self.current_path.parent))
        header.pack_start(up)
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        refresh.set_tooltip_text("Odśwież")
        refresh.connect("clicked", lambda *_: self.refresh())
        header.pack_start(refresh)

        self.location = Gtk.Entry()
        self.location.set_placeholder_text("Wpisz ścieżkę…")
        self.location.set_width_chars(32)
        self.location.connect("activate", self._location_entered)
        header.set_custom_title(self.location)
        new_folder = Gtk.Button.new_from_icon_name("folder-new-symbolic", Gtk.IconSize.BUTTON)
        new_folder.set_tooltip_text("Nowy folder")
        new_folder.connect("clicked", lambda *_: self.create_folder())
        header.pack_end(new_folder)
        hidden = Gtk.ToggleButton.new_with_label("Ukryte")
        hidden.set_tooltip_text("Pokaż pliki ukryte")
        hidden.connect("toggled", self._toggle_hidden)
        header.pack_end(hidden)

        search_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_row.set_margin_top(9); search_row.set_margin_bottom(9)
        search_row.set_margin_start(12); search_row.set_margin_end(12)
        search_icon = Gtk.Image.new_from_icon_name("system-search-symbolic", Gtk.IconSize.MENU)
        search_row.pack_start(search_icon, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Szukaj w tym folderze…")
        self.search.set_hexpand(True)
        self.search.connect("search-changed", lambda *_: self.refresh())
        search_row.pack_start(self.search, True, True, 0)
        root.pack_start(search_row, False, False, 0)

        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        root.pack_start(separator, False, False, 0)
        self.store = Gtk.ListStore(GdkPixbuf.Pixbuf, str, str, str, str, bool)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_headers_visible(True)
        self.tree.set_enable_search(True)
        self.tree.set_search_column(COLUMNS["name"])
        self.tree.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
        self.tree.connect("row-activated", self._row_activated)
        self.tree.connect("button-press-event", self._row_context)

        icon_renderer = Gtk.CellRendererPixbuf()
        icon_col = Gtk.TreeViewColumn("", icon_renderer, pixbuf=COLUMNS["icon"])
        icon_col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        icon_col.set_fixed_width(32)
        self.tree.append_column(icon_col)
        name_renderer = Gtk.CellRendererText()
        name_col = Gtk.TreeViewColumn("Nazwa", name_renderer, text=COLUMNS["name"])
        name_col.set_expand(True)
        name_col.set_resizable(True)
        self.tree.append_column(name_col)
        for title, index, width in (("Rozmiar", COLUMNS["size"], 105), ("Zmodyfikowano", COLUMNS["modified"], 165)):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            column.set_fixed_width(width)
            column.set_resizable(True)
            self.tree.append_column(column)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.tree)
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        sidebar.set_name("veyra-places")
        sidebar.set_size_request(148, -1)
        sidebar.set_margin_top(9); sidebar.set_margin_start(8); sidebar.set_margin_end(8)
        sidebar.pack_start(Gtk.Label(label="MIEJSCA", xalign=0), False, False, 5)
        home = Path.home()
        places = [
            ("Dom", home, "user-home-symbolic"),
            ("Pulpit", home / "Desktop", "user-desktop-symbolic"),
            ("Pobrane", home / "Downloads", "folder-download-symbolic"),
            ("Dokumenty", home / "Documents", "folder-documents-symbolic"),
            ("Obrazy", home / "Pictures", "folder-pictures-symbolic"),
            ("Muzyka", home / "Music", "folder-music-symbolic"),
            ("Wideo", home / "Videos", "folder-videos-symbolic"),
            ("System plików", Path("/"), "drive-harddisk-symbolic"),
        ]
        for label, place, icon_name in places:
            if label != "Dom" and not place.exists():
                continue
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_halign(Gtk.Align.FILL)
            button.get_style_context().add_class("place-button")
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
            line.pack_start(image, False, False, 0)
            line.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            button.add(line)
            button.connect("clicked", lambda _b, p=place: self.navigate(p))
            sidebar.pack_start(button, False, False, 0)
        content.pack_start(sidebar, False, False, 0)
        content.pack_start(scroller, True, True, 0)
        root.pack_start(content, True, True, 0)
        self.status = Gtk.Label(label="", xalign=0)
        self.status.get_style_context().add_class("statusbar")
        root.pack_start(self.status, False, False, 0)
        self.add(root)

    def navigate(self, path: Path, record: bool = True):
        try:
            target = path.expanduser().resolve(strict=True)
            if not target.is_dir():
                self._open_path(target)
                return
        except (OSError, RuntimeError) as exc:
            self._message(f"Nie można otworzyć folderu: {exc}")
            return
        self.current_path = target
        if record:
            if self.history_index < len(self.history) - 1:
                self.history = self.history[: self.history_index + 1]
            self.history.append(target)
            self.history = self.history[-100:]
            self.history_index = len(self.history) - 1
        self.location.set_text(str(target))
        self.refresh()
        self.back_button.set_sensitive(self.history_index > 0)
        self.forward_button.set_sensitive(self.history_index < len(self.history) - 1)

    def refresh(self):
        self.store.clear()
        query = self.search.get_text().strip().casefold()
        entries = []
        try:
            with os.scandir(self.current_path) as iterator:
                for entry in iterator:
                    if not self.show_hidden and entry.name.startswith("."):
                        continue
                    if query and query not in entry.name.casefold():
                        continue
                    try:
                        stat = entry.stat(follow_symlinks=False)
                        is_dir = entry.is_dir(follow_symlinks=True)
                        entries.append((not is_dir, entry.name.casefold(), Path(entry.path), is_dir, stat))
                    except OSError:
                        continue
        except OSError as exc:
            self._message(f"Brak dostępu do folderu: {exc}")
            self.status.set_text("Nie udało się odczytać zawartości folderu.")
            return False
        entries.sort(key=lambda item: (item[0], item[1]))
        for _not_dir, _sort_name, path, is_dir, stat in entries:
            try:
                icon = icon_for(path)
                modified = datetime.fromtimestamp(stat.st_mtime).strftime("%d.%m.%Y %H:%M")
                size = "—" if is_dir else format_size(stat.st_size)
                self.store.append([icon, path.name, size, modified, str(path), is_dir])
            except (OSError, ValueError):
                continue
        self.status.set_text(f"{len(entries)} elementów · {self.current_path}")
        return False

    def go_back(self):
        if self.history_index > 0:
            self.history_index -= 1
            self.navigate(self.history[self.history_index], record=False)

    def go_forward(self):
        if self.history_index < len(self.history) - 1:
            self.history_index += 1
            self.navigate(self.history[self.history_index], record=False)

    def _location_entered(self, _entry):
        text = self.location.get_text().strip()
        if text:
            self.navigate(Path(text))

    def _toggle_hidden(self, button):
        self.show_hidden = button.get_active()
        self.refresh()

    def _selected_path(self):
        model, iterator = self.tree.get_selection().get_selected()
        if iterator is None:
            return None
        try:
            return Path(model.get_value(iterator, COLUMNS["path"]))
        except (TypeError, ValueError):
            return None

    def _row_activated(self, _tree, path, _column):
        iterator = self.store.get_iter(path)
        target = Path(self.store.get_value(iterator, COLUMNS["path"]))
        if target.is_dir():
            self.navigate(target)
        else:
            self._open_path(target)

    def _open_path(self, path: Path):
        try:
            mime, _encoding = mimetypes.guess_type(str(path))
            if mime and mime.startswith("image/"):
                subprocess.Popen(["veyra-images", str(path.resolve())], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                Gio.AppInfo.launch_default_for_uri(path.resolve().as_uri(), None)
        except Exception as exc:
            self._message(f"Nie można otworzyć pliku: {exc}")

    def _row_context(self, _tree, event):
        if event.button != 3:
            return False
        row_info = self.tree.get_path_at_pos(int(event.x), int(event.y))
        if row_info:
            model_path = row_info[0]
            self.tree.get_selection().select_path(model_path)
        else:
            # A context click on empty space must not reuse a stale previous selection.
            self.tree.get_selection().unselect_all()
        selected = self._selected_path()
        if selected is None:
            menu = Gtk.Menu()
            self._menu_item(menu, "Nowy folder…", self.create_folder)
            self._menu_item(menu, "Odśwież", self.refresh)
            menu.show_all()
            menu.popup_at_pointer(event)
            return True
        menu = Gtk.Menu()
        self._menu_item(menu, "Otwórz", lambda: self.navigate(selected) if selected.is_dir() else self._open_path(selected))
        selected_mime, _encoding = mimetypes.guess_type(str(selected))
        if selected.is_file() and selected_mime and selected_mime.startswith("image/"):
            self._menu_item(menu, "Otwórz w Veyra Images", lambda: subprocess.Popen(["veyra-images", str(selected.resolve())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
        self._menu_item(menu, "Zmień nazwę…", lambda: self.rename_path(selected))
        self._menu_item(menu, "Przenieś do kosza", lambda: self.trash_path(selected))
        menu.append(Gtk.SeparatorMenuItem())
        self._menu_item(menu, "Otwórz terminal tutaj", lambda: self._open_terminal(selected if selected.is_dir() else selected.parent))
        self._menu_item(menu, "Kopiuj ścieżkę", lambda: self._copy_path(selected))
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    @staticmethod
    def _menu_item(menu, label, callback):
        item = Gtk.MenuItem(label=label)
        item.connect("activate", lambda *_: callback())
        menu.append(item)

    def create_folder(self):
        dialog = _new_modal_dialog("Nowy folder", self)
        dialog.add_button("Anuluj", Gtk.ResponseType.CANCEL)
        dialog.add_button("Utwórz", Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Nazwa folderu")
        entry.set_margin_top(12); entry.set_margin_bottom(12); entry.set_margin_start(14); entry.set_margin_end(14)
        dialog.get_content_area().pack_start(entry, True, True, 0)
        dialog.show_all()
        response = dialog.run()
        name = entry.get_text().strip()
        dialog.destroy()
        if response == Gtk.ResponseType.OK and name and name not in (".", "..") and "/" not in name:
            try:
                (self.current_path / name).mkdir()
                self.refresh()
            except OSError as exc:
                self._message(f"Nie można utworzyć folderu: {exc}")

    def rename_path(self, path: Path):
        dialog = _new_modal_dialog("Zmień nazwę", self)
        dialog.add_button("Anuluj", Gtk.ResponseType.CANCEL)
        dialog.add_button("Zapisz", Gtk.ResponseType.OK)
        entry = Gtk.Entry(); entry.set_text(path.name)
        entry.set_margin_top(12); entry.set_margin_bottom(12); entry.set_margin_start(14); entry.set_margin_end(14)
        dialog.get_content_area().pack_start(entry, True, True, 0)
        dialog.show_all()
        response = dialog.run()
        name = entry.get_text().strip()
        dialog.destroy()
        if response == Gtk.ResponseType.OK and name and name not in (".", "..") and "/" not in name:
            try:
                path.rename(path.with_name(name))
                self.refresh()
            except OSError as exc:
                self._message(f"Nie można zmienić nazwy: {exc}")

    def trash_path(self, path: Path):
        confirm = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                    buttons=Gtk.ButtonsType.CANCEL, text="Przenieść element do kosza?")
        confirm.format_secondary_text(path.name)
        confirm.add_button("Przenieś do kosza", Gtk.ResponseType.OK)
        response = confirm.run(); confirm.destroy()
        if response == Gtk.ResponseType.OK:
            try:
                Gio.File.new_for_path(str(path)).trash(None)
                self.refresh()
            except Exception as exc:
                self._message(f"Nie można przenieść do kosza: {exc}")

    def _open_terminal(self, path: Path):
        try:
            subprocess.Popen(["veyra-terminal", "--working-directory", str(path)], start_new_session=True)
        except OSError as exc:
            self._message(f"Nie można uruchomić Veyra Terminal: {exc}")

    def _copy_path(self, path: Path):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(str(path), -1)
        clipboard.store()

    def _key_press(self, _widget, event):
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        if state & Gdk.ModifierType.CONTROL_MASK and event.keyval in (Gdk.KEY_l, Gdk.KEY_L):
            self.location.grab_focus(); self.location.select_region(0, -1); return True
        if state & Gdk.ModifierType.CONTROL_MASK and event.keyval in (Gdk.KEY_n, Gdk.KEY_N):
            self.create_folder(); return True
        if event.keyval == Gdk.KEY_Delete:
            path = self._selected_path()
            if path: self.trash_path(path)
            return True
        if event.keyval == Gdk.KEY_BackSpace:
            self.navigate(self.current_path.parent); return True
        return False

    def _message(self, text: str):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
                                   buttons=Gtk.ButtonsType.OK, text=text)
        dialog.run(); dialog.destroy()


def main() -> int:
    path = None
    args = sys.argv[1:]
    if args and args[0] == "--working-directory" and len(args) > 1:
        path = args[1]
    elif args:
        candidate = args[0]
        if candidate.startswith("file://"):
            parsed = urlparse(candidate)
            path = unquote(parsed.path)
        elif "://" in candidate:
            try:
                Gio.AppInfo.launch_default_for_uri(candidate, None)
                return 0
            except Exception as exc:
                print(f"Veyra Files: nie udało się otworzyć URI: {exc}", file=sys.stderr)
                return 1
        else:
            path = candidate
    win = VeyraFiles(path)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
