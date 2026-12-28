#!/usr/bin/env python3
"""Veyra Wayland shell preview — native GTK Layer Shell surfaces, no X11 APIs."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gio, GLib, Gtk, GtkLayerShell, Gdk

from updatectl import (
    APP_VERSION, check_latest, download_release, install_release,
    read_pending_update, confirm_pending_update, rollback_pending_update,
)

ROOT = Path(__file__).resolve().parent
APP_DIR = Path.home() / ".local" / "share" / "macdock-glass"
CONFIG_DIR = Path.home() / ".config" / "macdock-glass"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
WEATHER_ASSETS = APP_DIR / "assets" / "weather"
DEFAULT_REPO = "Johnecky7/Veyra-Desktop"

try:
    from assets.veyra_widgets import weather_condition, parse_playerctl_output, compact_track_label
except Exception:
    sys.path.insert(0, str(APP_DIR / "assets"))
    from veyra_widgets import weather_condition, parse_playerctl_output, compact_track_label

CSS = b"""
* { font-family: 'Inter', 'Noto Sans', sans-serif; }
window { background: transparent; }
#veyra-topbar { background: rgba(15, 23, 39, .92); border: 1px solid rgba(255,255,255,.13); border-radius: 0 0 15px 15px; color: #eef4ff; padding: 3px 12px; }
#veyra-dock { background: rgba(17, 26, 43, .90); border: 1px solid rgba(255,255,255,.16); border-radius: 19px; padding: 6px 9px; color: #f3f6ff; }
button { background: transparent; color: #eaf1ff; border: 1px solid transparent; border-radius: 10px; padding: 4px 8px; box-shadow: none; }
button:hover { background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.14); }
button:active { background: rgba(111,160,237,.25); }
#brand { font-size: 13px; font-weight: 800; letter-spacing: .3px; color: #f5f8ff; }
.top-label { color: #dce7fa; font-size: 10px; font-weight: 650; }
.small-muted { color: #a9bad3; font-size: 9px; }
#clock { color: #eef4ff; font-weight: 700; font-size: 11px; padding: 0 7px; }
#update-button.update-available { background: rgba(85, 178, 139, .22); border-color: rgba(109, 220, 174, .52); color: #b6ffdc; }
#music-button { max-width: 190px; }
#music-label { color: #d9e7ff; font-size: 9px; }
#weather-button { background: rgba(255,255,255,.08); }
#weather-label { font-weight: 700; color: #f4f7ff; font-size: 10px; }
.dock-item { min-width: 45px; min-height: 48px; padding: 3px 7px; }
.dock-item image { -gtk-icon-shadow: 0 3px 8px rgba(0,0,0,.4); }
.dock-caption { color: #c9d6ec; font-size: 8px; }
popover, menu { background: rgba(20, 30, 48, .98); color: #edf3ff; border: 1px solid rgba(255,255,255,.15); border-radius: 15px; }
popover contents { background: transparent; padding: 10px; }
.app-row { border-radius: 9px; padding: 5px 8px; }
.app-row:hover { background: rgba(255,255,255,.10); }
.app-search { background: rgba(255,255,255,.10); color: white; border-radius: 10px; padding: 7px; }
.weather-card { background: rgba(22, 38, 61, .98); border: 1px solid rgba(255,255,255,.15); border-radius: 16px; padding: 13px; color: #f4f7ff; }
.weather-title { font-size: 15px; font-weight: 800; color: white; }
.weather-subtitle { font-size: 10px; color: #b5c5dc; }
"""


def load_settings() -> dict[str, Any]:
    try:
        value = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(settings: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temp = SETTINGS_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, SETTINGS_FILE)


def command_exists(*names: str) -> str | None:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def launch_command(*names: str) -> bool:
    executable = command_exists(*names)
    if not executable:
        return False
    try:
        subprocess.Popen([executable], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def request_json(url: str, timeout: int = 12) -> dict[str, Any]:
    if not url.startswith("https://api.open-meteo.com/") and not url.startswith("https://geocoding-api.open-meteo.com/"):
        raise ValueError("Niedozwolony adres usługi pogodowej.")
    req = urllib.request.Request(url, headers={"User-Agent": f"Veyra-Wayland/{APP_VERSION}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        payload = response.read(512_000)
    parsed = json.loads(payload.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("Usługa pogodowa zwróciła nieprawidłowe dane.")
    return parsed


class VeyraWayland(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.veyra.Desktop.Wayland")
        self.settings = load_settings()
        previous_repo = str(self.settings.get("update_repo") or "")
        if previous_repo.casefold() == "johnecky7/veyra":
            self.settings["update_repo"] = DEFAULT_REPO
            save_settings(self.settings)
            previous_repo = DEFAULT_REPO
        self.repo = previous_repo or DEFAULT_REPO
        self.update_info: dict[str, Any] | None = None
        self.update_busy = False
        self.weather_data: dict[str, Any] | None = None
        self.weather_busy = False
        self._menu_apps: list[Gio.AppInfo] = []
        self._menu_rows: list[tuple[Gtk.Widget, Gio.AppInfo, str]] = []

    def do_activate(self):
        if getattr(self, "topbar", None):
            self.topbar.present()
            return
        self._install_css()
        self._build_topbar()
        self._build_dock()
        self.topbar.show_all()
        self.dock.show_all()
        GLib.timeout_add_seconds(2, self._music_tick)
        GLib.timeout_add_seconds(12, self._startup_update_check)
        GLib.timeout_add_seconds(900, self._periodic_update_check)
        GLib.timeout_add_seconds(8, self._startup_weather)
        GLib.timeout_add_seconds(1800, self._periodic_weather)
        GLib.timeout_add(700, self._show_pending_update_confirmation)

    def _install_css(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def _layer_window(self, title: str, namespace: str, top: bool) -> Gtk.Window:
        window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        window.set_title(title)
        window.set_decorated(False)
        window.set_resizable(False)
        window.set_skip_taskbar_hint(True)
        window.set_skip_pager_hint(True)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, namespace)
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.TOP)
        if top:
            # Keep keyboard focus on demand so the app search and Update Center
            # can receive typing without permanently stealing focus from apps.
            try:
                GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.ON_DEMAND)
            except (AttributeError, ValueError):
                # Older GTK Layer Shell builds expose only the boolean API.
                GtkLayerShell.set_keyboard_interactivity(window, True)
            GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.LEFT, True)
            GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.RIGHT, True)
            GtkLayerShell.auto_exclusive_zone_enable(window)
        else:
            GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_margin(window, GtkLayerShell.Edge.BOTTOM, 12)
            GtkLayerShell.set_exclusive_zone(window, 0)
        return window

    def _build_topbar(self):
        self.topbar = self._layer_window("Veyra Wayland Top Bar", "veyra-topbar", True)
        self.topbar.set_name("veyra-topbar-window")
        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        root.set_name("veyra-topbar")
        brand_button = Gtk.Button()
        brand_button.set_relief(Gtk.ReliefStyle.NONE)
        brand = Gtk.Label(label="VEYRA", name="brand")
        brand_button.add(brand)
        brand_button.connect("clicked", self._toggle_app_menu)
        root.pack_start(brand_button, False, False, 0)

        self.launcher_button = Gtk.Button(label="Aplikacje  ▾")
        self.launcher_button.connect("clicked", self._toggle_app_menu)
        root.pack_start(self.launcher_button, False, False, 0)
        root.pack_start(Gtk.Box(), True, True, 0)

        self.music_button = Gtk.Button()
        self.music_button.set_name("music-button")
        self.music_label = Gtk.Label(label="Brak odtwarzacza", name="music-label")
        self.music_button.add(self.music_label)
        self.music_button.set_tooltip_text("MPRIS · kliknij, aby odtworzyć lub wstrzymać")
        self.music_button.connect("clicked", self._music_toggle)
        self.music_button.connect("button-press-event", self._music_context)
        root.pack_start(self.music_button, False, False, 0)

        self.weather_button = Gtk.Button()
        self.weather_button.set_name("weather-button")
        self.weather_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.weather_icon = Gtk.Image.new_from_icon_name("weather-clear-symbolic", Gtk.IconSize.MENU)
        self.weather_label = Gtk.Label(label="Pogoda", name="weather-label")
        self.weather_row.pack_start(self.weather_icon, False, False, 0)
        self.weather_row.pack_start(self.weather_label, False, False, 0)
        self.weather_button.add(self.weather_row)
        self.weather_button.connect("clicked", self._show_weather)
        self.weather_button.connect("button-press-event", self._weather_context)
        root.pack_start(self.weather_button, False, False, 0)

        self.update_button = Gtk.Button(label="Sprawdź aktualizacje")
        self.update_button.set_name("update-button")
        self.update_button.connect("clicked", self._open_update_center)
        root.pack_start(self.update_button, False, False, 0)

        self.clock = Gtk.Label(label="--:--", name="clock")
        root.pack_start(self.clock, False, False, 0)
        self.topbar.add(root)
        self._clock_tick()
        GLib.timeout_add_seconds(1, self._clock_tick)

    def _build_dock(self):
        self.dock = self._layer_window("Veyra Wayland Dock", "veyra-dock", False)
        self.dock_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.dock_box.set_name("veyra-dock")
        items = [
            ("Przeglądarka", "web-browser", ("firefox", "firefox-esr", "chromium", "brave-browser")),
            ("Pliki", "system-file-manager", ("nautilus", "dolphin", "thunar", "pcmanfm-qt", "pcmanfm")),
            ("Terminal", "utilities-terminal", ("kgx", "ptyxis", "konsole", "foot", "kitty", "alacritty", "gnome-terminal")),
            ("Ustawienia", "preferences-system", ("gnome-control-center", "systemsettings", "xfce4-settings-manager")),
            ("Sklep", "system-software-install", ("gnome-software", "plasma-discover", "bazaar")),
        ]
        for label, icon, commands in items:
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class("dock-item")
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG)
            image.set_pixel_size(26)
            text = Gtk.Label(label=label)
            text.get_style_context().add_class("dock-caption")
            column.pack_start(image, True, True, 0)
            column.pack_start(text, False, False, 0)
            button.add(column)
            button.set_tooltip_text(label)
            button.connect("clicked", self._launch_dock_command, commands, label)
            self.dock_box.pack_start(button, False, False, 0)
        self.dock.add(self.dock_box)

    def _launch_dock_command(self, _button, commands, label):
        if launch_command(*commands):
            return
        if label == "Pliki":
            try:
                subprocess.Popen(["xdg-open", str(Path.home())], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                pass
        self._message("Nie znaleziono aplikacji", f"Nie znaleziono programu dla: {label}.")

    def _clock_tick(self):
        if hasattr(self, "clock"):
            self.clock.set_text(time.strftime("%H:%M"))
        return True

    def _toggle_app_menu(self, _button):
        if getattr(self, "app_popover", None) and self.app_popover.get_visible():
            self.app_popover.popdown()
            return
        self._build_app_menu()
        self.app_popover.show_all()
        self.app_popover.popup()
        self.app_search.grab_focus()

    def _build_app_menu(self):
        if getattr(self, "app_popover", None):
            self.app_popover.destroy()
        self.app_popover = Gtk.Popover.new(self.launcher_button)
        self.app_popover.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        box.set_size_request(340, 430)
        self.app_search = Gtk.SearchEntry()
        self.app_search.set_placeholder_text("Wyszukaj aplikację…")
        self.app_search.get_style_context().add_class("app-search")
        box.pack_start(self.app_search, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.app_list = Gtk.ListBox()
        self.app_list.set_selection_mode(Gtk.SelectionMode.NONE)
        scroll.add(self.app_list)
        box.pack_start(scroll, True, True, 0)
        self.app_popover.add(box)
        self._menu_rows.clear()
        self._menu_apps = sorted(
            [app for app in Gio.AppInfo.get_all() if app.should_show() and app.get_name()],
            key=lambda app: app.get_name().casefold(),
        )
        for app in self._menu_apps:
            name = app.get_name()
            row = Gtk.ListBoxRow()
            row.get_style_context().add_class("app-row")
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            icon = app.get_icon()
            image = Gtk.Image.new_from_gicon(icon, Gtk.IconSize.DIALOG) if icon else Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
            image.set_pixel_size(24)
            label = Gtk.Label(label=name, xalign=0)
            line.pack_start(image, False, False, 0)
            line.pack_start(label, True, True, 0)
            row.add(line)
            self.app_list.add(row)
            self._menu_rows.append((row, app, name.casefold()))
        self.app_search.connect("search-changed", self._filter_apps)
        self.app_list.connect("row-activated", self._activate_app_row)

    def _filter_apps(self, entry):
        query = entry.get_text().strip().casefold()
        for row, _app, name in self._menu_rows:
            row.set_visible(not query or query in name)

    def _activate_app_row(self, _list, row):
        for candidate, app, _name in self._menu_rows:
            if candidate is row:
                self._activate_app_info(row, app)
                return

    def _activate_app_info(self, _row, app):
        try:
            app.launch([], None)
            self.app_popover.popdown()
        except Exception as exc:
            self._message("Nie udało się uruchomić aplikacji", str(exc))

    def _music_state(self):
        if not shutil.which("playerctl"):
            return None
        try:
            result = subprocess.run(
                ["playerctl", "-a", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}\t{{playerName}}"],
                capture_output=True, text=True, timeout=2, check=False,
            )
            return parse_playerctl_output(result.stdout) if result.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    def _music_tick(self):
        if not hasattr(self, "music_label"):
            return False
        state = self._music_state()
        label = compact_track_label(state, 30)
        self.music_label.set_text(label)
        if state:
            self.music_button.set_tooltip_text(f"{state.get('title')} · {state.get('artist')} · {state.get('player')}")
        else:
            self.music_button.set_tooltip_text("Nie wykryto aktywnego odtwarzacza MPRIS")
        return True

    def _music_toggle(self, _button):
        if not shutil.which("playerctl"):
            self._message("Brak playerctl", "Zainstaluj playerctl z menedżera pakietów.")
            return
        subprocess.Popen(["playerctl", "play-pause"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _music_context(self, _widget, event):
        if event.button != 3:
            return False
        menu = Gtk.Menu()
        for label, command in (("Poprzedni utwór", "previous"), ("Odtwórz / wstrzymaj", "play-pause"), ("Następny utwór", "next")):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i, cmd=command: subprocess.Popen(["playerctl", cmd]) if shutil.which("playerctl") else None)
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def _weather_context(self, _widget, event):
        if event.button != 3:
            return False
        menu = Gtk.Menu()
        actions = [
            ("Ustaw lokalizację…", self._weather_set_location),
            ("Odśwież pogodę", lambda: self._weather_fetch(force=True)),
            ("Ukryj pogodę", lambda: self.weather_button.hide()),
        ]
        for label, callback in actions:
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _item, cb=callback: cb())
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def _show_weather(self, _button):
        if getattr(self, "weather_popover", None):
            self.weather_popover.destroy()
        self.weather_popover = Gtk.Popover.new(self.weather_button)
        self.weather_popover.set_position(Gtk.PositionType.BOTTOM)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.set_size_request(245, -1)
        card.get_style_context().add_class("weather-card")
        title = Gtk.Label(label="Pogoda Veyra", xalign=0)
        title.get_style_context().add_class("weather-title")
        card.pack_start(title, False, False, 0)
        data = self.weather_data
        if data:
            location = Gtk.Label(label=str(data.get("location", "Twoja lokalizacja")), xalign=0)
            temp = Gtk.Label(label=f"{data.get('temperature', '—')}°C · {data.get('condition', 'Warunki zmienne')}", xalign=0)
            temp.get_style_context().add_class("weather-title")
            wind = Gtk.Label(label=f"Wiatr: {data.get('wind', '—')} km/h", xalign=0)
            wind.get_style_context().add_class("weather-subtitle")
            card.pack_start(location, False, False, 0)
            card.pack_start(temp, False, False, 0)
            card.pack_start(wind, False, False, 0)
        else:
            note = Gtk.Label(label="Ustaw miasto w menu prawym przyciskiem, aby pobrać prognozę.", xalign=0, wrap=True)
            note.get_style_context().add_class("weather-subtitle")
            card.pack_start(note, False, False, 0)
        self.weather_popover.add(card)
        self.weather_popover.show_all()
        self.weather_popover.popup()

    def _weather_set_location(self):
        dialog = Gtk.Dialog(title="Lokalizacja pogody", transient_for=self.topbar, modal=True)
        dialog.add_button("Anuluj", Gtk.ResponseType.CANCEL)
        dialog.add_button("Zapisz", Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Miasto, np. Warszawa")
        entry.set_text(str(self.settings.get("weather_location", "")))
        area = dialog.get_content_area()
        area.set_spacing(8)
        area.set_margin_top(12); area.set_margin_bottom(12); area.set_margin_start(12); area.set_margin_end(12)
        area.pack_start(Gtk.Label(label="Podaj miasto. Nazwa zostanie wysłana do Open-Meteo w celu znalezienia współrzędnych.", xalign=0, wrap=True), False, False, 0)
        area.pack_start(entry, False, False, 0)
        dialog.show_all()
        response = dialog.run()
        city = entry.get_text().strip()
        dialog.destroy()
        if response == Gtk.ResponseType.OK and city:
            self.settings["weather_location"] = city
            self.settings.pop("weather_latitude", None)
            self.settings.pop("weather_longitude", None)
            save_settings(self.settings)
            self._weather_fetch(force=True)

    def _startup_weather(self):
        if self.settings.get("weather_latitude") is not None and self.settings.get("weather_longitude") is not None:
            self._weather_fetch()
        return False

    def _periodic_weather(self):
        if self.settings.get("weather_enabled", True) and self.settings.get("weather_latitude") is not None:
            self._weather_fetch()
        return True

    def _weather_fetch(self, force=False):
        if self.weather_busy:
            return
        lat = self.settings.get("weather_latitude")
        lon = self.settings.get("weather_longitude")
        city = str(self.settings.get("weather_location", "")).strip()
        if lat is None or lon is None:
            if not city:
                self.weather_label.set_text("Ustaw pogodę")
                return
        self.weather_busy = True
        def worker():
            try:
                local_lat, local_lon = lat, lon
                location = city or "Twoja lokalizacja"
                if local_lat is None or local_lon is None:
                    query = urllib.parse.urlencode({"name": city, "count": 1, "language": "pl", "format": "json"})
                    geo = request_json("https://geocoding-api.open-meteo.com/v1/search?" + query)
                    results = geo.get("results") or []
                    if not results:
                        raise RuntimeError("Nie znaleziono miasta.")
                    item = results[0]
                    local_lat, local_lon = float(item["latitude"]), float(item["longitude"])
                    location = str(item.get("name") or city)
                query = urllib.parse.urlencode({
                    "latitude": local_lat, "longitude": local_lon,
                    "current": "temperature_2m,weather_code,is_day,wind_speed_10m",
                    "timezone": "auto",
                })
                forecast = request_json("https://api.open-meteo.com/v1/forecast?" + query)
                current = forecast.get("current") or {}
                condition, icon = weather_condition(int(current.get("weather_code", -1)), bool(current.get("is_day", 1)))
                result = {
                    "location": location,
                    "temperature": round(float(current.get("temperature_2m", 0))),
                    "wind": round(float(current.get("wind_speed_10m", 0))),
                    "condition": condition, "icon": icon, "latitude": float(local_lat), "longitude": float(local_lon),
                }
                error = None
            except Exception as exc:
                result, error = None, str(exc)
            GLib.idle_add(self._weather_result, result, error)
        threading.Thread(target=worker, daemon=True, name="VeyraWeatherWayland").start()

    def _weather_result(self, result, error):
        self.weather_busy = False
        if error:
            self.weather_label.set_text("Pogoda niedostępna")
            self.weather_button.set_tooltip_text(str(error))
            return False
        self.weather_data = result
        self.settings.update({
            "weather_latitude": result["latitude"], "weather_longitude": result["longitude"],
            "weather_location": result["location"], "weather_text": result["condition"],
            "weather_updated": int(time.time()),
        })
        save_settings(self.settings)
        self.weather_label.set_text(f"{result['temperature']}°")
        self.weather_button.set_tooltip_text(f"{result['location']} · {result['condition']}")
        icon_path = WEATHER_ASSETS / f"{result['icon']}.svg"
        if icon_path.is_file():
            self.weather_icon.set_from_file(str(icon_path))
            self.weather_icon.set_pixel_size(19)
        return False

    def _startup_update_check(self):
        self._check_updates(manual=False)
        return False

    def _periodic_update_check(self):
        self._check_updates(manual=False)
        return True

    def _check_updates(self, manual=False):
        if self.update_busy:
            return
        self.update_busy = True
        def worker():
            try:
                info = check_latest(self.repo, APP_VERSION)
            except Exception as exc:
                info = {"error": str(exc)}
            GLib.idle_add(self._update_result, info, manual)
        threading.Thread(target=worker, daemon=True, name="VeyraUpdateWayland").start()

    def _update_result(self, info, manual=False):
        self.update_busy = False
        if info.get("error"):
            self.update_button.set_label("Aktualizacje ⚠")
            self.update_button.set_tooltip_text(str(info["error"]))
            if manual:
                self._message("Nie udało się sprawdzić aktualizacji", str(info["error"]))
            return False
        self.update_info = info
        if info.get("update_available"):
            version = str(info.get("latest_version") or "")
            self.update_button.set_label(f"Aktualizuj · {version}")
            self.update_button.get_style_context().add_class("update-available")
            self.update_button.set_tooltip_text(f"Dostępna wersja Veyra {version}. Kliknij, aby zainstalować bez ręcznego pobierania ZIP-a.")
            if not manual and self.settings.get("update_notified_version") != version:
                self._notify(f"Dostępna aktualizacja Veyra {version}", "Otwórz przycisk Aktualizuj na górnym pasku.")
                self.settings["update_notified_version"] = version
                save_settings(self.settings)
        elif info.get("no_stable_releases"):
            self.update_button.set_label("Preview · brak stabilnego wydania")
            self.update_button.get_style_context().remove_class("update-available")
            self.update_button.set_tooltip_text("To wydanie Veyra jest wersją preview. Stabilne aktualizacje pojawią się tutaj po publikacji.")
            if manual:
                self._message("Wersja preview", "Brak nowszego stabilnego wydania. Ta wersja preview pozostaje zainstalowana.")
        else:
            self.update_button.set_label("Veyra aktualna")
            self.update_button.get_style_context().remove_class("update-available")
            self.update_button.set_tooltip_text(f"Zainstalowana wersja: {APP_VERSION}")
            if manual:
                self._message("Veyra jest aktualna", f"Masz już wersję {APP_VERSION}.")
        return False

    def _open_update_center(self, _button):
        info = self.update_info or {}
        dialog = Gtk.Dialog(title="Veyra Update Center", transient_for=self.topbar, modal=True)
        dialog.set_default_size(490, 390)
        dialog.add_button("Zamknij", Gtk.ResponseType.CLOSE)
        check_btn = dialog.add_button("Sprawdź ponownie", Gtk.ResponseType.APPLY)
        update_btn = dialog.add_button("Aktualizuj teraz", Gtk.ResponseType.ACCEPT)
        update_btn.get_style_context().add_class("suggested-action")
        area = dialog.get_content_area()
        area.set_spacing(8); area.set_margin_top(14); area.set_margin_bottom(14); area.set_margin_start(14); area.set_margin_end(14)
        title = Gtk.Label(label=f"Veyra Desktop {APP_VERSION}", xalign=0)
        title.set_markup(f"<b>Veyra Desktop {APP_VERSION}</b>")
        area.pack_start(title, False, False, 0)
        status = Gtk.Label(label="Sprawdzam status wydania…" if not info else str(info.get("release_name") or info.get("error") or "Brak informacji"), xalign=0, wrap=True)
        area.pack_start(status, False, False, 0)
        notes = Gtk.Label(label=str(info.get("body") or "Aktualizacje są instalowane bezpośrednio z publicznych wydań Veyra."), xalign=0, wrap=True)
        notes.set_selectable(True)
        area.pack_start(notes, True, True, 0)
        update_btn.set_sensitive(bool(info.get("update_available")))
        check_btn.connect("clicked", lambda *_: (status.set_text("Sprawdzam GitHub Releases…"), self._check_updates(manual=True)))
        update_btn.connect("clicked", lambda *_: (dialog.destroy(), self._install_update()))
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def _install_update(self):
        info = self.update_info or {}
        if not info.get("update_available"):
            self._check_updates(manual=True)
            return
        expected = str(info.get("latest_version") or "")
        confirm = Gtk.MessageDialog(transient_for=self.topbar, modal=True,
                                    message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.CANCEL,
                                    text=f"Zainstalować Veyra {expected}?")
        confirm.format_secondary_text("Veyra pobierze wydanie z GitHuba, zweryfikuje ZIP, wykona kopię zapasową i uruchomi nową powłokę.")
        confirm.add_button("Aktualizuj", Gtk.ResponseType.ACCEPT)
        response = confirm.run(); confirm.destroy()
        if response != Gtk.ResponseType.ACCEPT:
            return
        self.update_button.set_sensitive(False)
        self.update_button.set_label("Pobieranie…")
        def worker():
            try:
                with tempfile.TemporaryDirectory(prefix="veyra-wayland-update-") as temp_dir:
                    archive = download_release(info, Path(temp_dir))
                    result = install_release(archive, expected_version=expected, app_dir=APP_DIR,
                                             start_watchdog=True, confirmation_seconds=20)
                error = None
            except Exception as exc:
                result, error = None, str(exc)
            GLib.idle_add(self._update_installed, result, error)
        threading.Thread(target=worker, daemon=True, name="VeyraUpdateInstall").start()

    def _update_installed(self, result, error):
        self.update_button.set_sensitive(True)
        if error:
            self.update_button.set_label("Aktualizuj")
            self._message("Aktualizacja nie powiodła się", str(error))
            return False
        self._notify(f"Zainstalowano Veyra {result.get('version', '')}", "Uruchamiam ponownie powłokę Wayland…")
        GLib.timeout_add(900, self._restart_shell)
        return False

    def _restart_shell(self):
        script = APP_DIR / "veyra_wayland_shell.py"
        if not script.is_file():
            script = Path(__file__).resolve()
        os.execv(sys.executable, [sys.executable, str(script)])
        return False

    def _show_pending_update_confirmation(self):
        """Require a successful first launch before the independent rollback watchdog expires."""
        pending = read_pending_update()
        if not pending:
            return False

        dialog = Gtk.Dialog(title="Veyra · Potwierdź aktualizację", transient_for=self.topbar, modal=True)
        dialog.set_default_size(440, 210)
        dialog.set_keep_above(True)
        dialog.set_deletable(False)
        area = dialog.get_content_area()
        area.set_spacing(10)
        area.set_margin_top(16); area.set_margin_bottom(14)
        area.set_margin_start(16); area.set_margin_end(16)
        title = Gtk.Label(label=f"Veyra {pending.get('version', '')} została uruchomiona", xalign=0)
        title.get_style_context().add_class("weather-title")
        area.pack_start(title, False, False, 0)
        description = Gtk.Label(
            label="Sprawdź, czy pasek, dock, menu i aplikacje działają. Zachowaj aktualizację, aby ją zatwierdzić. "
                  "Gdy nic nie wybierzesz, Veyra automatycznie przywróci poprzednią wersję.",
            xalign=0, wrap=True,
        )
        description.get_style_context().add_class("weather-subtitle")
        area.pack_start(description, False, False, 0)
        countdown = Gtk.Label(label="Pozostały czas: 20 s", xalign=0)
        area.pack_start(countdown, False, False, 0)
        keep_button = dialog.add_button("Zachowaj aktualizację", Gtk.ResponseType.ACCEPT)
        restore_button = dialog.add_button("Przywróć kopię zapasową", Gtk.ResponseType.REJECT)
        keep_button.get_style_context().add_class("suggested-action")
        restore_button.get_style_context().add_class("destructive-action")
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        state = {"busy": False, "timer": 0}

        def finish_restore(result, error):
            state["busy"] = False
            if error:
                countdown.set_text("Błąd przywracania: " + str(error))
                return False
            dialog.destroy()
            self._notify("Przywrócono poprzednią wersję Veyra", "Uruchamiam ponownie powłokę…")
            GLib.timeout_add(500, self._restart_shell)
            return False

        def on_response(_dialog, response):
            if state["busy"]:
                return
            if response == Gtk.ResponseType.ACCEPT:
                if confirm_pending_update():
                    if state["timer"]:
                        GLib.source_remove(state["timer"])
                    dialog.destroy()
                    self._notify(f"Zachowano aktualizację Veyra {pending.get('version', '')}", "Nowa wersja jest zatwierdzona.")
                else:
                    countdown.set_text("Nie znaleziono aktualizacji oczekującej na potwierdzenie.")
                return
            if response == Gtk.ResponseType.REJECT:
                state["busy"] = True
                keep_button.set_sensitive(False); restore_button.set_sensitive(False)
                countdown.set_text("Przywracanie poprzedniej wersji…")
                def worker():
                    try:
                        result = rollback_pending_update(restart=False)
                        error = None
                    except Exception as exc:
                        result, error = None, str(exc)
                    GLib.idle_add(finish_restore, result, error)
                threading.Thread(target=worker, daemon=True, name="VeyraWaylandRollback").start()

        def tick():
            current = read_pending_update()
            if current is None:
                return False
            remaining = max(0, int(float(current["deadline"]) - time.time() + 0.999))
            countdown.set_text(f"Pozostały czas: {remaining} s")
            if remaining <= 0:
                keep_button.set_sensitive(False); restore_button.set_sensitive(False)
                countdown.set_text("Czas minął. Automatycznie przywracam poprzednią wersję…")
                return False
            return True

        dialog.connect("response", on_response)
        dialog.connect("delete-event", lambda *_: True)
        dialog.show_all()
        state["timer"] = GLib.timeout_add(200, tick)
        tick()
        return False

    def _notify(self, title, body):
        if shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "Veyra Desktop", title + "\n" + body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _message(self, title, body):
        dialog = Gtk.MessageDialog(transient_for=getattr(self, "topbar", None), modal=True,
                                   message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK, text=title)
        dialog.format_secondary_text(body)
        dialog.run(); dialog.destroy()


def main() -> int:
    if os.environ.get("XDG_SESSION_TYPE", "wayland").casefold() != "wayland":
        print("Veyra Wayland wymaga sesji Wayland. Zaloguj się do sesji Veyra Desktop (Wayland).", file=sys.stderr)
        return 2
    if not os.environ.get("WAYLAND_DISPLAY"):
        print("Brak WAYLAND_DISPLAY. Nie uruchomiono natywnej sesji Wayland.", file=sys.stderr)
        return 2
    if os.environ.get("DISPLAY") and os.environ.get("GDK_BACKEND", "wayland") != "wayland":
        print("Veyra Wayland wymaga GDK_BACKEND=wayland.", file=sys.stderr)
        return 2
    app = VeyraWayland()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
