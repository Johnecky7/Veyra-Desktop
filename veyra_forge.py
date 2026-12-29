#!/usr/bin/env python3
"""Veyra Forge — safe, declarative desktop tweak manager for XFCE/X11."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, Gio, GLib

APP_NAME = "Veyra Forge"
CONFIG_DIR = Path.home() / ".config" / "macdock-glass"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
USER_MOD_DIR = Path.home() / ".config" / "veyra-shell" / "mods"
INSTALLED_MOD_DIR = Path.home() / ".local" / "share" / "veyra-shell" / "mods"
# Previous releases shipped fullscreen pointer overlays that could intercept input.
# Ignore user/bundled manifests that still try to enable those legacy settings.
UNSAFE_LEGACY_SETTINGS = {
    "pointer_trail", "pointer_trail_length", "pointer_trail_intensity",
    "cursor_theme", "cursor_size", "show_clock",
}

HIDDEN_LEGACY_MODS = {
    # Retired visual gimmicks and duplicate controls from early experiments.
    "dock-clock", "cursor-obsidian", "cursor-pearl", "motion-opacity",
    "resize-opacity", "window-wobble-lite", "example-soft-motion",
    "show-workspace-icons", "pointer-motion-blur", "pointer-soft-trail",
    "no-pointer-telemetry", "mouse-trail", "pointer-trail",
}
SOCKET = Path.home() / ".cache" / "macdock-glass" / "control.sock"

ALLOWED_SETTINGS = {
    "reduced_motion", "dock_auto_hide", "show_clock", "show_workspace_switcher",
    "weather_enabled", "panel_style", "rainbow_animate",
    "topbar_scale", "dock_scale", "dock_icon_size",
    "animation_ms", "dock_hide_delay_ms", "low_memory_mode",
    "theme", "icon_theme",
}
ALLOWED_XFCONF = {
    "xfwm4": {
        "/general/use_compositing", "/general/snap_to_windows", "/general/wrap_layout",
        "/general/focus_new", "/general/raise_on_click", "/general/cycle_workspaces",
    },
    "xsettings": {"/Gtk/CursorThemeName", "/Gtk/CursorThemeSize", "/Net/ThemeName", "/Net/IconThemeName"},
}
CSS = """
* { font-family: 'Inter', 'Noto Sans', sans-serif; }
window, window.background { background: #111827; color: #eef4ff; }
headerbar { background: #192437; border: 0; min-height: 54px; }
#forge-root { background: #111827; }
#forge-sidebar { background: #151f30; border-right: 1px solid rgba(255,255,255,.07); padding: 14px; }
button.forge-category { background: transparent; color: #bdc9dc; border: 0; border-radius: 10px; padding: 9px 12px; }
button.forge-category:selected, button.forge-category.active { background: rgba(91,150,230,.2); color: #fff; }
#forge-card { background: rgba(255,255,255,.055); border: 1px solid rgba(255,255,255,.08); border-radius: 15px; padding: 13px; }
.forge-title { color: #f5f8ff; font-size: 13px; font-weight: 700; }
.forge-description { color: #a6b5cb; font-size: 10px; }
.forge-caption { color: #90a2bd; font-size: 10px; }
entry { background: #1d2b40; color: #f5f8ff; border: 1px solid rgba(255,255,255,.1); border-radius: 10px; padding: 8px; }
button.forge-action { background: #263d5e; color: #eef4ff; border: 1px solid rgba(150,185,235,.16); border-radius: 10px; padding: 8px 12px; }
button.forge-action:hover { background: #31527c; }
switch { margin: 3px; }
"""


def run(args: list[str], timeout: float = 4) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def load_settings() -> dict[str, Any]:
    try:
        value = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(value: dict[str, Any]) -> None:
    """Atomically write shared settings without colliding with other Veyra apps."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".settings.", suffix=".tmp", dir=str(CONFIG_DIR))
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, SETTINGS_FILE)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def send_reload() -> None:
    try:
        import socket
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        sock.settimeout(.3)
        sock.sendto(b"reload-settings", str(SOCKET))
        sock.close()
    except OSError:
        pass


def load_mods() -> list[dict[str, Any]]:
    mods: dict[str, dict[str, Any]] = {}
    for directory in (INSTALLED_MOD_DIR, USER_MOD_DIR):
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*.json")):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(item, dict) or not item.get("id") or not item.get("name"):
                    continue
                if str(item.get("id")) in HIDDEN_LEGACY_MODS:
                    continue
                if item.get("schema", 1) != 1:
                    continue
                # User mods can extend the app, but cannot provide executable code.
                if not isinstance(item.get("enable", []), list) or not isinstance(item.get("disable", []), list):
                    continue
                actions = item.get("enable", []) + item.get("disable", [])
                # Forge accepts only its small, declarative allow-list. Old
                # cursor/clock/animation gimmicks are deliberately hidden.
                if any(not isinstance(action, dict) or action.get("type") not in {"setting", "xfconf"}
                       for action in actions):
                    continue
                if any(action.get("type") == "setting" and action.get("key") in UNSAFE_LEGACY_SETTINGS
                       for action in actions):
                    continue
                mods[str(item["id"])] = item
            except (OSError, json.JSONDecodeError):
                continue
    return sorted(mods.values(), key=lambda m: (str(m.get("category", "Inne")), str(m.get("name", "")).casefold()))


def apply_action(action: dict[str, Any], settings: dict[str, Any]) -> None:
    kind = action.get("type")
    if kind == "setting":
        key = str(action.get("key", ""))
        if key not in ALLOWED_SETTINGS:
            raise ValueError(f"Niedozwolone ustawienie Veyra: {key}")
        value = action.get("value")
        numeric_ranges = {
            "topbar_scale": (70, 115), "dock_scale": (65, 120),
            "dock_icon_size": (18, 36), "animation_ms": (120, 650),
            "dock_hide_delay_ms": (150, 1800),
        }
        boolean_keys = {
            "reduced_motion", "dock_auto_hide", "show_clock", "show_workspace_switcher",
            "weather_enabled", "rainbow_animate", "low_memory_mode",
        }
        string_choices = {
            "theme": {"system", "light", "dark"},
            "panel_style": {"liquid", "graphite", "frost", "aurora", "sunset", "emerald", "custom", "rainbow"},
            "icon_theme": {"system", "Papirus"},
        }
        if key in numeric_ranges:
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"Ustawienie {key} wymaga liczby całkowitej")
            low, high = numeric_ranges[key]
            if not low <= value <= high:
                raise ValueError(f"Ustawienie {key} musi mieścić się w zakresie {low}–{high}")
        elif key in boolean_keys:
            if not isinstance(value, bool):
                raise ValueError(f"Ustawienie {key} wymaga wartości logicznej")
        elif key in string_choices:
            if not isinstance(value, str) or value not in string_choices[key]:
                raise ValueError(f"Niedozwolona wartość dla ustawienia {key}: {value!r}")
        else:
            raise ValueError(f"To ustawienie nie ma bezpiecznego walidatora: {key}")
        settings[key] = value
        return
    if kind == "xfconf":
        channel, prop = str(action.get("channel", "")), str(action.get("property", ""))
        if channel not in ALLOWED_XFCONF or prop not in ALLOWED_XFCONF[channel]:
            raise ValueError(f"Niedozwolona właściwość xfconf: {channel}:{prop}")
        value = str(action.get("value", ""))
        value_type = str(action.get("value_type", "string"))
        if value_type not in {"string", "int", "bool", "double"}:
            raise ValueError("Nieobsługiwany typ xfconf")
        if value_type == "bool" and value.casefold() not in {"true", "false"}:
            raise ValueError("Wartość bool xfconf musi być true albo false")
        if value_type == "int":
            try:
                int(value)
            except ValueError as exc:
                raise ValueError("Wartość int xfconf musi być liczbą całkowitą") from exc
        if value_type == "double":
            try:
                float(value)
            except ValueError as exc:
                raise ValueError("Wartość double xfconf musi być liczbą") from exc
        result = run(["xfconf-query", "-c", channel, "-p", prop, "-s", value])
        if result is None or result.returncode != 0:
            result = run(["xfconf-query", "-c", channel, "-p", prop, "--create", "-t", value_type, "-s", value])
        if result is None or result.returncode != 0:
            raise RuntimeError(f"Nie udało się ustawić {channel}:{prop}")
        return
    # Cursor themes are managed in Veyra Preferences, not by Forge mods.
    raise ValueError(f"Nieobsługiwany rodzaj akcji moda: {kind}")


class VeyraForge(Gtk.Window):
    CATEGORIES = ["Wszystkie", "Wygląd", "Panel i Dock", "Okna i pulpity", "Wydajność", "Prywatność"]

    def __init__(self):
        super().__init__(title="Veyra Forge")
        self.set_default_size(980, 690)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("veyra-forge")
        self.settings = load_settings()
        self.mods = load_mods()
        self.active_category = "Wszystkie"
        self.cards: list[tuple[Gtk.Widget, dict[str, Any]]] = []
        self._rolling_back_switch = False
        self.provider = Gtk.CssProvider()
        self._apply_forge_style(str(self.settings.get("forge_style", "dark")))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._build()
        self.render_mods()

    def _apply_forge_style(self, style: str):
        """Apply one of the bundled Forge palettes using GTK 3-supported CSS."""
        style = style if style in {"dark", "light", "aurora", "system"} else "dark"
        if style == "system":
            preferred = False
            try:
                settings = Gtk.Settings.get_default()
                preferred = bool(settings.get_property("gtk-application-prefer-dark-theme"))
            except Exception:
                pass
            style = "dark" if preferred else "light"
        css = CSS
        if style == "light":
            replacements = {
                "#111827": "#f1f5fb", "#eef4ff": "#1c2a40", "#192437": "#ffffff",
                "#151f30": "#e8eef6", "#bdc9dc": "#344760", "#f5f8ff": "#1c2a40",
                "#a6b5cb": "#60748e", "#90a2bd": "#71839b", "#1d2b40": "#ffffff",
                "#263d5e": "#e6edf7", "#31527c": "#d8e4f2",
            }
            for old, new in replacements.items():
                css = css.replace(old, new)
            css += "\n#forge-sidebar { background: #e8eef6; } #forge-card { background: #ffffff; border-color: rgba(40,65,95,.12); } headerbar { color: #1c2a40; }"
        elif style == "aurora":
            css += "\n#forge-root { background: #101e2d; } #forge-sidebar { background: #182b3c; } #forge-card { background: rgba(73,119,145,.17); border-color: rgba(157,222,230,.18); } button.forge-category.active { background: rgba(105,190,196,.23); }"
        try:
            self.provider.load_from_data(css.encode("utf-8"))
            self.settings["forge_style"] = style
        except GLib.Error as exc:
            print(f"Veyra Forge: nie udało się zastosować palety {style}: {exc}", file=sys.stderr)
            self.provider.load_from_data(b"window { background-color: #111827; color: #eef4ff; } button { padding: 7px; } entry { padding: 7px; }")

    def _set_forge_style(self, _combo):
        style = self.style_combo.get_active_id() or "dark"
        self._apply_forge_style(style)
        save_settings(self.settings)

    def _build(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_name("forge-root")
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("Veyra Forge")
        header.set_subtitle("Ustawienia pulpitu i motywy")
        self.set_titlebar(header)
        profile = Gtk.MenuButton()
        profile.add(Gtk.Label(label="Profil ▾"))
        profile.set_popup(self._profile_menu())
        header.pack_end(profile)
        self.style_combo = Gtk.ComboBoxText()
        for key, label in (("system", "System"), ("light", "Jasny"), ("dark", "Ciemny"), ("aurora", "Aurora")):
            self.style_combo.append(key, label)
        self.style_combo.set_active_id(str(self.settings.get("forge_style", "dark")))
        self.style_combo.connect("changed", self._set_forge_style)
        header.pack_end(self.style_combo)
        root.pack_start(header, False, False, 0)

        layout = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sidebar.set_name("forge-sidebar")
        sidebar.set_size_request(190, -1)
        logo_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        logo = Gtk.Image.new_from_icon_name("veyra-forge", Gtk.IconSize.DIALOG)
        logo.set_pixel_size(36)
        logo_row.pack_start(logo, False, False, 0)
        brand = Gtk.Label(label="Veyra Forge\nLinux Mod Lab", xalign=0)
        brand.get_style_context().add_class("forge-title")
        logo_row.pack_start(brand, True, True, 0)
        sidebar.pack_start(logo_row, False, False, 9)
        self.category_buttons = []
        for category in self.CATEGORIES:
            button = Gtk.Button(label=category)
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class("forge-category")
            if category == self.active_category:
                button.get_style_context().add_class("active")
            button.connect("clicked", self._select_category, category)
            sidebar.pack_start(button, False, False, 0)
            self.category_buttons.append(button)
        note = Gtk.Label(label="Mody Veyra są deklaratywne: zmieniają tylko ustawienia użytkownika i dozwolone klucze XFCE. Nie uruchamiają obcego kodu jako root.", xalign=0, wrap=True)
        note.get_style_context().add_class("forge-caption")
        note.set_margin_top(16)
        sidebar.pack_end(note, False, False, 0)
        layout.pack_start(sidebar, False, False, 0)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(18); content.set_margin_bottom(18); content.set_margin_start(18); content.set_margin_end(18)
        heading = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        title = Gtk.Label(label="Personalizuj swój pulpit", xalign=0)
        title.get_style_context().add_class("forge-title")
        subtitle = Gtk.Label(label="Włączaj i wyłączaj mody bez edycji plików konfiguracyjnych.", xalign=0)
        subtitle.get_style_context().add_class("forge-caption")
        heading.pack_start(title, False, False, 0)
        heading.pack_start(subtitle, False, False, 0)
        content.pack_start(heading, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Szukaj ustawienia lub motywu…")
        self.search.connect("search-changed", lambda *_: self.render_mods())
        content.pack_start(self.search, False, False, 0)
        self.summary = Gtk.Label(xalign=0)
        self.summary.get_style_context().add_class("forge-caption")
        content.pack_start(self.summary, False, False, 0)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_shadow_type(Gtk.ShadowType.NONE)
        self.flow = Gtk.FlowBox()
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_homogeneous(True)
        self.flow.set_min_children_per_line(1)
        self.flow.set_max_children_per_line(2)
        self.flow.set_column_spacing(10)
        self.flow.set_row_spacing(10)
        self.scroller.add(self.flow)
        content.pack_start(self.scroller, True, True, 0)
        layout.pack_start(content, True, True, 0)
        root.pack_start(layout, True, True, 0)
        self.add(root)

    def _profile_menu(self):
        menu = Gtk.Menu()
        for label, key in (("Zrównoważony", "balanced"), ("Lekki – mniej pracy w tle", "lite"), ("Efekty wizualne", "visual")):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda *_a, profile=key: self.apply_profile(profile))
            menu.append(item)
        menu.show_all()
        return menu

    def _select_category(self, _button, category):
        self.active_category = category
        for button in self.category_buttons:
            button.get_style_context().remove_class("active")
            if button.get_label() == category:
                button.get_style_context().add_class("active")
        self.render_mods()

    def render_mods(self):
        for child in self.flow.get_children():
            self.flow.remove(child)
        self.cards = []
        query = self.search.get_text().strip().casefold()
        visible = 0
        enabled_count = 0
        for mod in self.mods:
            category = str(mod.get("category", "Inne"))
            if self.active_category not in ("Wszystkie", category):
                continue
            if query and query not in (str(mod.get("name", "")) + " " + str(mod.get("description", "")) + " " + category).casefold():
                continue
            enabled = bool(mod.get("enabled", self.settings.get(f"mod:{mod.get('id')}", False)))
            enabled_count += int(enabled)
            visible += 1
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.set_name("forge-card")
            text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            name = Gtk.Label(label=str(mod.get("name", "Mod")), xalign=0)
            name.get_style_context().add_class("forge-title")
            desc = Gtk.Label(label=str(mod.get("description", "")), xalign=0, wrap=True)
            desc.get_style_context().add_class("forge-description")
            text_box.pack_start(name, False, False, 0)
            text_box.pack_start(desc, False, False, 0)
            card.pack_start(text_box, True, True, 0)
            switch = Gtk.Switch()
            switch.set_valign(Gtk.Align.CENTER)
            switch.set_active(enabled)
            switch.connect("notify::active", self._mod_toggled, mod)
            card.pack_end(switch, False, False, 0)
            self.flow.add(card)
            self.cards.append((card, mod))
        self.summary.set_text(f"{visible} mody · {enabled_count} aktywnych · katalog rozszerzeń: ~/.config/veyra-shell/mods")
        self.flow.show_all()

    def _mod_toggled(self, switch, _pspec, mod):
        if self._rolling_back_switch:
            return
        enabled = switch.get_active()
        actions = mod.get("enable" if enabled else "disable", [])
        original = dict(self.settings)
        try:
            for action in actions:
                apply_action(action, self.settings)
            self.settings[f"mod:{mod['id']}"] = enabled
            save_settings(self.settings)
            send_reload()
            self.show_toast(f"{mod.get('name')}: {'włączono' if enabled else 'wyłączono'}")
        except Exception as exc:
            self.settings = original
            self._rolling_back_switch = True
            switch.set_active(not enabled)
            self._rolling_back_switch = False
            self.error_dialog(str(exc))

    def apply_profile(self, profile: str):
        if profile == "lite":
            self.settings.update({"forge_profile": "lite", "low_memory_mode": True, "reduced_motion": True,
                                  "weather_enabled": False, "rainbow_animate": False,
                                  "animation_ms": 170, "panel_style": "graphite"})
            message = "Profil Lekki ogranicza animacje Veyra i odświeżanie dodatków. Nie wyłącza usług Ubuntu."
        elif profile == "visual":
            self.settings.update({"forge_profile": "visual", "low_memory_mode": False, "reduced_motion": False,
                                  "panel_style": "liquid", "animation_ms": 300})
            message = "Włączono profil efektów wizualnych Veyra."
        else:
            self.settings.update({"forge_profile": "balanced", "low_memory_mode": False, "reduced_motion": False,
                                  "panel_style": "liquid", "animation_ms": 240})
            message = "Przywrócono profil zrównoważony Veyra."
        save_settings(self.settings)
        send_reload()
        self.info_dialog(message)
        self.render_mods()

    def show_toast(self, message: str):
        self.summary.set_text(message)
        GLib.timeout_add_seconds(3, self.render_mods)

    def error_dialog(self, message: str):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE, text="Nie udało się zastosować modyfikacji")
        dialog.format_secondary_text(message)
        dialog.run(); dialog.destroy()

    def info_dialog(self, message: str):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
                                   buttons=Gtk.ButtonsType.OK, text="Profil Veyra")
        dialog.format_secondary_text(message)
        dialog.run(); dialog.destroy()


def main() -> int:
    if not os.environ.get("DISPLAY") or os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "wayland":
        print("Veyra Forge wymaga sesji graficznej X11.", file=sys.stderr)
        return 2
    window = VeyraForge()
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
