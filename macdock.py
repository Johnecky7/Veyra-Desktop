#!/usr/bin/env python3
"""Veyra Desktop 0.12.11 — cursor loading fix and shake-to-locate."""
from __future__ import annotations

import json
import math
import colorsys
import os
import re
import subprocess
import sys
import time
import socket
import signal
import threading
import urllib.request
import shutil
import importlib.util
import faulthandler
import tempfile
from urllib.parse import urlencode
from pathlib import Path
from typing import Any
from functools import lru_cache

_WIDGET_HELPERS_PATH = Path(__file__).resolve().parent / "assets" / "veyra_widgets.py"
_WIDGET_HELPERS_SPEC = importlib.util.spec_from_file_location("veyra_widget_helpers", _WIDGET_HELPERS_PATH)
if _WIDGET_HELPERS_SPEC is None or _WIDGET_HELPERS_SPEC.loader is None:
    raise ImportError(f"Brakuje modułu widżetów Veyra: {_WIDGET_HELPERS_PATH}")
_WIDGET_HELPERS = importlib.util.module_from_spec(_WIDGET_HELPERS_SPEC)
_WIDGET_HELPERS_SPEC.loader.exec_module(_WIDGET_HELPERS)
weather_condition = _WIDGET_HELPERS.weather_condition
parse_playerctl_output = _WIDGET_HELPERS.parse_playerctl_output
compact_track_label = _WIDGET_HELPERS.compact_track_label
parse_geolocation_payload = _WIDGET_HELPERS.parse_geolocation_payload
format_media_time = _WIDGET_HELPERS.format_media_time
parse_ip_command_output = _WIDGET_HELPERS.parse_ip_command_output
valid_ip_address = _WIDGET_HELPERS.valid_ip_address

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Gdk, GLib, Wnck, GdkPixbuf, Gio

from updatectl import (
    APP_VERSION, check_latest, check_release_catalog, download_release, install_release,
    version_key, read_pending_update, confirm_pending_update, rollback_pending_update,
)

try:
    import cairo
except Exception:  # pragma: no cover - optional drawing fallback
    cairo = None

def _new_modal_dialog(title: str, parent):
    """Create a modal GTK dialog without deprecated constructor properties."""
    dialog = Gtk.Dialog()
    dialog.set_title(title)
    if parent is not None:
        dialog.set_transient_for(parent)
    dialog.set_modal(True)
    return dialog


def confirm_action(parent, title: str, message: str, confirm_label: str = "Usuń") -> bool:
    """Ask before a destructive action and default to the safe response."""
    dialog = _new_modal_dialog(title, parent)
    dialog.add_button("Anuluj", Gtk.ResponseType.CANCEL)
    confirm = dialog.add_button(confirm_label, Gtk.ResponseType.OK)
    confirm.get_style_context().add_class("destructive-action")
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    label = Gtk.Label(label=message, xalign=0)
    label.set_line_wrap(True)
    label.set_max_width_chars(54)
    label.set_margin_top(14)
    label.set_margin_bottom(14)
    label.set_margin_start(16)
    label.set_margin_end(16)
    dialog.get_content_area().pack_start(label, True, True, 0)
    dialog.show_all()
    try:
        return dialog.run() == Gtk.ResponseType.OK
    finally:
        dialog.destroy()


APP_NAME = "Veyra Desktop"
VERSION = APP_VERSION
CONFIG_DIR = Path.home() / ".config" / "macdock-glass"
DATA_DIR = Path.home() / ".local" / "share" / "macdock-glass"
LAUNCHERS_FILE = CONFIG_DIR / "launchers.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
CONTROL_SOCKET = Path.home() / ".cache" / "macdock-glass" / "control.sock"
DEFAULT_LAUNCHERS = [
    {"name": "Firefox", "icon": "firefox", "command": ["firefox"], "match": ["firefox"]},
    {"name": "Veyra Files", "icon": "veyra-files", "command": ["veyra-files"], "match": ["veyra-files", "veyra files"]},
    {"name": "Veyra Terminal", "icon": "veyra-terminal", "command": ["veyra-terminal"], "match": ["veyra-terminal", "veyra terminal"]},
    {"name": "Edytor", "icon": "accessories-text-editor", "command": ["mousepad"], "match": ["mousepad"]},
    {"name": "Ustawienia", "icon": "preferences-system", "command": ["xfce4-settings-manager"], "match": ["xfce4-settings-manager"]},
    {"name": "Veyra Wallpaper", "icon": "veyra-wallpaper", "command": ["veyra-wallpaper"], "match": ["veyra-wallpaper", "veyra wallpaper"]},
    {"name": "Veyra Images", "icon": "veyra-images", "command": ["veyra-images"], "match": ["veyra-images", "veyra images"]},
]
DEFAULT_SETTINGS = {
    "theme": "system", "reduced_motion": False, "animation_ms": 260,
    "dock_hide_delay_ms": 520, "dock_auto_hide": True, "show_clock": True,
    "dock_icon_size": 24, "dock_width_ratio": 0.70,
    "topbar_scale": 84, "dock_scale": 82,
    "topbar_order": [], "panel_style": "liquid", "rainbow_animate": False,
    "panel_custom_color": "#6587bd", "show_workspace_switcher": True,
    "icon_theme": "system", "weather_enabled": True, "weather_text": "Pogoda",
    "weather_display_mode": "inline", "music_widget_enabled": True, "music_refresh_seconds": 8,
    "launch_animation": True,
    "low_memory_mode": True,
    "weather_location": "", "weather_latitude": None, "weather_longitude": None,
    "weather_updated": 0, "weather_error": "", "cursor_theme": "Veyra-Obsidian", "cursor_v091_migrated": True,
    "cursor_size": 24, "cursor_shake_to_locate": True, "pointer_trail": False, "pointer_trail_length": 8,
    "pointer_trail_intensity": 58, "forge_profile": "balanced",
    "forge_style": "dark", "update_repo": "Johnecky7/Veyra-Desktop", "update_auto_check": True,
    "update_last_check": 0, "update_later_version": "", "update_available_version": "", "update_cache": {},
    "wallpaper_mode": "ambient", "wallpaper_enabled": True,
    "wallpaper_file": "", "wallpaper_playlist": [], "wallpaper_index": 0,
    "wallpaper_interval_seconds": 720, "wallpaper_video_interval_seconds": 8,
    "gpu_monitor_enabled": False,
    "gpu_refresh_seconds": 5, "performance_v080_migrated": False,
    "wallpaper_v080_initialized": False,
}

LIGHT_CSS = r"""
* { font-family: "Inter", "Noto Sans", sans-serif; }
window, window.background { background: transparent; }
#dock-shell {
  background-image: linear-gradient(to bottom, rgba(255,255,255,.86), rgba(236,241,249,.76) 48%, rgba(196,208,228,.68));
  border: 1px solid rgba(255,255,255,.92); border-bottom: 0px;
  border-radius: 12px 12px 0 0;
  padding: 0px 4px 0 4px;
  box-shadow: 0 -6px 24px rgba(20,34,58,.15), inset 0 1px 0 rgba(255,255,255,.98);
}
#dock-shell:hover { background-image: linear-gradient(to bottom, rgba(255,255,255,.86), rgba(242,246,252,.72) 48%, rgba(209,221,240,.63)); }
#workspace-track { background: rgba(57,77,111,.10); border: 1px solid rgba(255,255,255,.56); border-radius: 12px; padding: 2px; }
button.workspace-card { background: transparent; border: 1px solid transparent; border-radius: 9px; color: rgba(25,39,62,.74); padding: 1px 4px; min-width: 23px; min-height: 25px; box-shadow: none; }
button.workspace-card:hover { background: rgba(255,255,255,.47); border-color: rgba(255,255,255,.68); }
button.workspace-card.drop-target { background: rgba(92,151,226,.34); border-color: rgba(74,132,207,.85); box-shadow: 0 0 0 2px rgba(74,132,207,.18); }
button.workspace-card.active { background: linear-gradient(to bottom, rgba(255,255,255,.96), rgba(220,231,247,.83)); color: #203654; border-color: rgba(255,255,255,.96); box-shadow: 0 2px 7px rgba(36,54,83,.12), inset 0 1px 0 white; }
.workspace-number { font-family: "Inter", "Noto Sans", sans-serif; font-size: 8px; font-weight: bold; color: inherit; }
.workspace-mini { opacity: .94; }
button.workspace-action { background: transparent; border: 1px solid transparent; border-radius: 8px; color: rgba(25,39,62,.76); padding: 0 4px; min-width: 21px; min-height: 23px; box-shadow: none; font-size: 11px; font-weight: bold; }
button.workspace-action:hover { background: rgba(255,255,255,.55); border-color: rgba(255,255,255,.72); }
.workspace-feedback { background: rgba(115,155,211,.23); }
#dock-divider { background: rgba(51,69,100,.18); min-width: 1px; margin: 6px 3px; }
button.dock-item { background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 0 1px; min-width: 30px; min-height: 32px; box-shadow: none; }
button.dock-item.drop-target { background: rgba(117,157,216,.30); border-color: rgba(95,137,198,.72); }
button.dock-item.minimize-flash { background: rgba(117,157,216,.24); border-color: rgba(95,137,198,.55); }
button.dock-item.launch-flash { background: rgba(90,137,205,.28); border-color: rgba(78,123,190,.68); }
button.dock-item:hover { background: rgba(255,255,255,.42); border-color: rgba(255,255,255,.62); }
button.dock-item.active-app { background: rgba(255,255,255,.38); border-color: rgba(255,255,255,.58); }
button.dock-item image { -gtk-icon-shadow: 0 3px 8px rgba(0,0,0,.24); }
.dock-indicator { color: rgba(35,57,88,.78); font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; min-height: 3px; }
button.utility-button { background: rgba(255,255,255,.30); border: 1px solid rgba(255,255,255,.47); border-radius: 9px; color: #233750; padding: 2px 4px; min-width: 21px; min-height: 21px; box-shadow: none; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
button.utility-button:hover { background: rgba(255,255,255,.68); border-color: rgba(255,255,255,.88); }
#dock-clock { color: rgba(24,39,62,.91); font-family: "Inter", "Noto Sans", sans-serif; font-size: 8px; font-weight: bold; padding: 0px 3px; }
#dock-hint { color: rgba(36,53,79,.60); font-family: "Inter", "Noto Sans", sans-serif; font-size: 8px; font-weight: bold; padding: 0px 3px; }
#gpu-label { color: rgba(24,39,62,.82); font-family: "Inter", "Noto Sans", sans-serif; font-size: 8px; font-weight: bold; padding: 0 2px; }
progressbar.gpu-meter { min-width: 46px; min-height: 5px; }
progressbar.gpu-meter trough { background: rgba(43,64,96,.15); border-radius: 5px; min-height: 5px; }
progressbar.gpu-meter progress { background: linear-gradient(to right,#78a6d8,#58bfa6); border-radius: 5px; min-height: 5px; }
menu, popover { background: rgba(247,249,253,.97); border: 1px solid rgba(255,255,255,.96); border-radius: 15px; padding: 6px; box-shadow: 0 12px 34px rgba(20,32,55,.20); }
menuitem { color: #20314b; border-radius: 9px; padding: 7px 12px; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
menuitem:hover { background: rgba(110,151,213,.19); }
separator { background: rgba(58,76,108,.14); }
.popover-card { background: transparent; color: #20314b; padding: 12px; }
.popover-title { color: #20314b; font-family: "Inter", "Noto Sans", sans-serif; font-size: 12px; font-weight: bold; }
.popover-subtitle { color: rgba(32,49,75,.62); font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; }
.scale trough { background: rgba(43,64,96,.15); border-radius: 6px; min-height: 6px; }
.scale highlight { background: linear-gradient(to right, #7d9ecc, #5f83b8); border-radius: 6px; }
.scale slider { background: #fff; border: 1px solid rgba(76,99,134,.35); min-width: 12px; min-height: 12px; border-radius: 8px; }
button.popover-action { background: rgba(117,147,190,.13); border: 1px solid rgba(255,255,255,.6); border-radius: 10px; color: #233750; padding: 6px 9px; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
button.popover-action:hover { background: rgba(117,147,190,.24); }

#topbar-shell {
  background-color: rgba(246,249,255,.985);
  background-image: linear-gradient(to bottom, rgba(255,255,255,.985), rgba(238,243,251,.975));
  border: 0; border-radius: 0;
  padding: 2px 10px 3px 10px;
  box-shadow: 0 3px 16px rgba(20,34,58,.14), inset 0 -1px 0 rgba(150,169,199,.18);
}
button.topbar-button { background: rgba(255,255,255,.55); border: 1px solid rgba(191,205,225,.45); border-radius: 8px; color: #233750; padding: 3px 8px; min-height: 25px; box-shadow: none; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
button.topbar-button:hover { background: rgba(255,255,255,.72); border-color: rgba(255,255,255,.9); }
button.top-task { background: transparent; border: 1px solid transparent; border-radius: 8px; color: rgba(30,46,70,.84); padding: 2px 7px; min-width: 90px; min-height: 27px; box-shadow: none; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; }
button.top-task:hover, button.top-task.top-task-hover { background: rgba(255,255,255,.68); border-color: rgba(255,255,255,.9); box-shadow: 0 5px 16px rgba(30,50,80,.16), inset 0 1px 0 white; }
button.top-task.drop-target { background: rgba(92,151,226,.30); border-color: rgba(74,132,207,.85); box-shadow: inset 0 0 0 1px rgba(74,132,207,.22); }
.top-task-row.drop-target { background: rgba(92,151,226,.12); border-radius: 8px; }
button.top-task.active { background: rgba(255,255,255,.76); border-color: rgba(255,255,255,.92); color: #203654; box-shadow: 0 2px 7px rgba(36,54,83,.10), inset 0 1px 0 white; }
button.top-task.other-workspace { border-style: dashed; border-color: rgba(100,125,162,.30); }
.top-task-workspace-badge { background: rgba(78,108,151,.15); border-radius: 5px; color: rgba(35,58,91,.82); padding: 1px 3px; font-size: 8px; font-weight: bold; }
#topbar-empty-tasks { color: rgba(50,67,94,.58); font-size: 9px; padding: 0 7px; }
#topbar-active { color: rgba(28,44,68,.76); font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; padding: 0 7px; }
#topbar-clock { color: rgba(24,39,62,.91); font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; padding: 0 5px; }
#topbar-divider { background: rgba(51,69,100,.16); min-width: 1px; margin: 4px 3px; }
button#topbar-logo-button { background: transparent; border: 0; border-radius: 9px; padding: 1px 5px; min-width: 30px; min-height: 27px; box-shadow: none; }
button#topbar-logo-button:hover { background: rgba(255,255,255,.62); }
#topbar-weather { color: rgba(24,39,62,.91); font-size: 10px; font-weight: bold; padding: 0 4px; }


#launcher-backdrop { background: rgba(10,16,28,.46); }
#launcher-shell { background-image: linear-gradient(to bottom, rgba(255,255,255,.97), rgba(232,239,250,.965)); border: 1px solid rgba(255,255,255,.97); border-radius: 25px; padding: 19px; box-shadow: 0 24px 80px rgba(13,25,48,.32), inset 0 1px 0 white; }
.launcher-heading { color: #1d2c43; font-size: 19px; font-weight: bold; }
.launcher-caption { color: rgba(35,52,77,.58); font-size: 10px; }
entry.launcher-search { background: rgba(255,255,255,.82); border: 1px solid rgba(125,149,184,.25); border-radius: 14px; padding: 10px 13px; color: #1e2d43; font-size: 14px; }
button.launcher-category { background: transparent; border: 1px solid transparent; border-radius: 11px; color: #334864; padding: 8px 10px; font-size: 11px; }
button.launcher-category:hover, button.launcher-category.selected { background: rgba(104,143,199,.16); border-color: rgba(255,255,255,.82); }
button.launcher-app { background: rgba(255,255,255,.48); border: 1px solid rgba(255,255,255,.7); border-radius: 15px; color: #263a57; padding: 10px 7px; min-width: 104px; min-height: 96px; }
button.launcher-app:hover { background: rgba(255,255,255,.88); border-color: rgba(117,151,202,.42); box-shadow: 0 6px 18px rgba(41,65,101,.12); }
.launcher-app-name { color: #263a57; font-size: 10px; }
.launcher-quick { background: rgba(255,255,255,.54); border: 1px solid rgba(255,255,255,.75); border-radius: 11px; color: #314762; padding: 7px 10px; font-size: 10px; }
#switcher-shell { background-image: linear-gradient(to bottom, rgba(255,255,255,.96), rgba(226,235,248,.94)); border: 1px solid white; border-radius: 23px; padding: 16px; box-shadow: 0 22px 65px rgba(12,24,44,.3); }
button.switcher-card { background: rgba(255,255,255,.5); border: 1px solid rgba(255,255,255,.8); border-radius: 15px; color: #263a57; padding: 12px; min-width: 115px; min-height: 105px; }
button.switcher-card.selected { background: rgba(134,168,216,.34); border-color: rgba(89,132,195,.72); box-shadow: 0 0 0 2px rgba(111,153,214,.15); }
#overview-backdrop { background: rgba(12,20,34,.48); }
#overview-shell { background-image: linear-gradient(to bottom, rgba(250,252,255,.97), rgba(226,235,248,.96)); border: 1px solid rgba(255,255,255,.96); border-radius: 27px; padding: 20px; box-shadow: 0 28px 90px rgba(8,19,38,.36), inset 0 1px 0 white; }
.overview-title { color: #1c2d47; font-size: 22px; font-weight: bold; }
.overview-caption { color: rgba(32,49,75,.62); font-size: 10px; }
entry.overview-search { background: rgba(255,255,255,.86); border: 1px solid rgba(125,149,184,.28); border-radius: 14px; padding: 10px 13px; color: #1e2d43; font-size: 13px; }
button.overview-card { background: rgba(255,255,255,.55); border: 1px solid rgba(255,255,255,.86); border-radius: 17px; color: #263a57; padding: 8px; min-width: 220px; min-height: 165px; box-shadow: 0 5px 16px rgba(37,57,88,.08); }
button.overview-card:hover { background: rgba(255,255,255,.92); border-color: rgba(111,151,207,.52); box-shadow: 0 10px 28px rgba(37,57,88,.17); }
.overview-window-title { color: #243650; font-size: 11px; font-weight: bold; }
.overview-window-meta { color: rgba(36,54,80,.58); font-size: 9px; }
.overview-preview { background: rgba(38,54,77,.10); border: 1px solid rgba(105,128,161,.18); border-radius: 10px; }
button.overview-close { background: rgba(255,255,255,.62); border: 1px solid rgba(145,164,193,.25); border-radius: 10px; color: #263a57; padding: 6px 9px; }


/* Veyra 0.7.1: compact, stable task targets; no hover geometry changes. */
#launcher-shell { border-radius: 18px; padding: 15px; }
#overview-backdrop { background: rgba(17,22,32,.72); }
#overview-shell { background-image: none; background-color: rgba(246,248,252,.94); border: 1px solid rgba(255,255,255,.55); border-radius: 22px; padding: 22px; box-shadow: 0 24px 80px rgba(0,0,0,.26); }
.overview-title { color: #242a35; font-size: 25px; }
.overview-caption { color: rgba(42,49,61,.64); }
button.overview-workspace { background: rgba(255,255,255,.76); border: 1px solid rgba(60,70,88,.13); border-radius: 12px; color: #303848; padding: 7px 13px; font-size: 10px; }
button.overview-workspace:hover, button.overview-workspace.active { background: #e95420; border-color: #e95420; color: white; }
button.overview-card { border-radius: 13px; min-height: 172px; }
button.overview-card:hover { border-color: rgba(233,84,32,.72); box-shadow: 0 12px 30px rgba(31,40,55,.20); }

"""

DARK_CSS = r"""
* { font-family: "Inter", "Noto Sans", sans-serif; }
window, window.background { background: transparent; }
#dock-shell {
  background-image: linear-gradient(to bottom, rgba(51,59,76,.88), rgba(29,36,51,.84) 48%, rgba(14,19,30,.88));
  border: 1px solid rgba(255,255,255,.23); border-bottom: 0px;
  border-radius: 12px 12px 0 0; padding: 0px 4px 0 4px;
  box-shadow: 0 -6px 26px rgba(0,0,0,.36), inset 0 1px 0 rgba(255,255,255,.22);
}
#dock-shell:hover { background-image: linear-gradient(to bottom, rgba(61,70,89,.90), rgba(33,41,58,.86) 48%, rgba(18,24,37,.91)); }
#workspace-track { background: rgba(0,0,0,.22); border: 1px solid rgba(255,255,255,.13); border-radius: 12px; padding: 2px; }
button.workspace-card { background: transparent; border: 1px solid transparent; border-radius: 9px; color: rgba(239,244,253,.73); padding: 1px 4px; min-width: 23px; min-height: 25px; box-shadow: none; }
button.workspace-card:hover { background: rgba(255,255,255,.10); border-color: rgba(255,255,255,.16); }
button.workspace-card.drop-target { background: rgba(104,157,226,.32); border-color: rgba(139,185,244,.82); box-shadow: 0 0 0 2px rgba(139,185,244,.18); }
button.workspace-card.active { background: linear-gradient(to bottom, rgba(116,131,157,.55), rgba(70,84,108,.52)); color: #fff; border-color: rgba(255,255,255,.29); box-shadow: 0 2px 10px rgba(0,0,0,.23), inset 0 1px 0 rgba(255,255,255,.22); }
.workspace-number { font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; color: inherit; }
.workspace-mini { opacity: .98; }
button.workspace-action { background: transparent; border: 1px solid transparent; border-radius: 8px; color: rgba(239,244,253,.82); padding: 0 4px; min-width: 21px; min-height: 23px; box-shadow: none; font-size: 11px; font-weight: bold; }
button.workspace-action:hover { background: rgba(255,255,255,.13); border-color: rgba(255,255,255,.19); }
.workspace-feedback { background: rgba(123,158,210,.26); }
#dock-divider { background: rgba(255,255,255,.18); min-width: 1px; margin: 7px 3px; }
button.dock-item { background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 0 1px; min-width: 30px; min-height: 32px; box-shadow: none; }
button.dock-item.drop-target { background: rgba(122,159,216,.27); border-color: rgba(164,190,230,.65); }
button.dock-item.minimize-flash { background: rgba(122,159,216,.22); border-color: rgba(164,190,230,.48); }
button.dock-item.launch-flash { background: rgba(122,159,216,.25); border-color: rgba(164,190,230,.58); }
button.dock-item:hover { background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.18); }
button.dock-item.active-app { background: rgba(255,255,255,.10); border-color: rgba(255,255,255,.18); }
button.dock-item image { -gtk-icon-shadow: 0 3px 9px rgba(0,0,0,.50); }
.dock-indicator { color: rgba(245,248,255,.87); font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; min-height: 3px; }
button.utility-button { background: rgba(255,255,255,.09); border: 1px solid rgba(255,255,255,.15); border-radius: 9px; color: #f0f4fc; padding: 2px 4px; min-width: 21px; min-height: 21px; box-shadow: none; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
button.utility-button:hover { background: rgba(255,255,255,.18); border-color: rgba(255,255,255,.29); }
#dock-clock { color: rgba(247,249,255,.94); font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; padding: 0px 5px; }
#dock-hint { color: rgba(230,237,250,.58); font-family: "Inter", "Noto Sans", sans-serif; font-size: 8px; font-weight: bold; padding: 0px 3px; }
#gpu-label { color: rgba(235,242,252,.86); font-family: "Inter", "Noto Sans", sans-serif; font-size: 8px; font-weight: bold; padding: 0 2px; }
progressbar.gpu-meter { min-width: 46px; min-height: 5px; }
progressbar.gpu-meter trough { background: rgba(255,255,255,.15); border-radius: 5px; min-height: 5px; }
progressbar.gpu-meter progress { background: linear-gradient(to right,#78a6d8,#58bfa6); border-radius: 5px; min-height: 5px; }
menu, popover { background: rgba(31,39,54,.98); border: 1px solid rgba(255,255,255,.17); border-radius: 15px; padding: 6px; box-shadow: 0 12px 34px rgba(0,0,0,.46); }
menuitem { color: #edf2fb; border-radius: 9px; padding: 7px 12px; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
menuitem:hover { background: rgba(135,164,209,.23); }
separator { background: rgba(255,255,255,.13); }
.popover-card { background: transparent; color: #edf2fb; padding: 12px; }
.popover-title { color: #f4f7fc; font-family: "Inter", "Noto Sans", sans-serif; font-size: 12px; font-weight: bold; }
.popover-subtitle { color: rgba(226,234,248,.64); font-family: "Inter", "Noto Sans", sans-serif; font-size: 9px; font-weight: bold; }
.scale trough { background: rgba(255,255,255,.15); border-radius: 6px; min-height: 6px; }
.scale highlight { background: linear-gradient(to right, #9bb9e7, #77a0db); border-radius: 6px; }
.scale slider { background: #f4f7fc; border: 1px solid rgba(0,0,0,.16); min-width: 12px; min-height: 12px; border-radius: 8px; }
button.popover-action { background: rgba(255,255,255,.09); border: 1px solid rgba(255,255,255,.15); border-radius: 10px; color: #f0f4fc; padding: 6px 9px; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
button.popover-action:hover { background: rgba(255,255,255,.17); }

#topbar-shell {
  background-color: rgba(16,21,32,.985);
  background-image: linear-gradient(to bottom, rgba(34,42,57,.99), rgba(17,23,36,.985));
  border: 0; border-radius: 0;
  padding: 2px 10px 3px 10px;
  box-shadow: 0 3px 18px rgba(0,0,0,.34), inset 0 -1px 0 rgba(255,255,255,.11);
}
button.topbar-button { background: rgba(255,255,255,.09); border: 1px solid rgba(255,255,255,.15); border-radius: 8px; color: #f0f4fc; padding: 3px 8px; min-height: 25px; box-shadow: none; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; }
button.topbar-button:hover { background: rgba(255,255,255,.18); border-color: rgba(255,255,255,.29); }
button.top-task { background: transparent; border: 1px solid transparent; border-radius: 8px; color: rgba(239,244,253,.86); padding: 2px 7px; min-width: 90px; min-height: 27px; box-shadow: none; font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; }
button.top-task:hover, button.top-task.top-task-hover { background: rgba(255,255,255,.16); border-color: rgba(255,255,255,.29); box-shadow: 0 5px 18px rgba(0,0,0,.24), inset 0 1px 0 rgba(255,255,255,.18); }
button.top-task.drop-target { background: rgba(104,157,226,.30); border-color: rgba(139,185,244,.82); box-shadow: inset 0 0 0 1px rgba(139,185,244,.24); }
.top-task-row.drop-target { background: rgba(104,157,226,.14); border-radius: 8px; }
button.top-task.active { background: rgba(255,255,255,.15); border-color: rgba(255,255,255,.24); color: #fff; box-shadow: 0 2px 8px rgba(0,0,0,.22), inset 0 1px 0 rgba(255,255,255,.13); }
button.top-task.other-workspace { border-style: dashed; border-color: rgba(180,198,226,.28); }
.top-task-workspace-badge { background: rgba(185,205,238,.18); border-radius: 5px; color: rgba(240,246,255,.88); padding: 1px 3px; font-size: 8px; font-weight: bold; }
#topbar-empty-tasks { color: rgba(224,234,250,.55); font-size: 9px; padding: 0 7px; }
#topbar-active { color: rgba(242,246,253,.80); font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; padding: 0 7px; }
#topbar-clock { color: rgba(247,249,255,.94); font-family: "Inter", "Noto Sans", sans-serif; font-size: 10px; font-weight: bold; padding: 0 6px; }
#topbar-divider { background: rgba(255,255,255,.15); min-width: 1px; margin: 5px 3px; }

#launcher-backdrop { background: rgba(0,0,0,.57); }
#launcher-shell { background-image: linear-gradient(to bottom, rgba(38,47,64,.985), rgba(18,25,39,.985)); border: 1px solid rgba(255,255,255,.19); border-radius: 25px; padding: 19px; box-shadow: 0 24px 80px rgba(0,0,0,.56), inset 0 1px 0 rgba(255,255,255,.12); }
.launcher-heading { color: #f1f5fc; font-size: 19px; font-weight: bold; }
.launcher-caption { color: rgba(225,234,248,.58); font-size: 10px; }
entry.launcher-search { background: rgba(0,0,0,.22); border: 1px solid rgba(255,255,255,.14); border-radius: 14px; padding: 10px 13px; color: #f3f6fc; font-size: 14px; }
button.launcher-category { background: transparent; border: 1px solid transparent; border-radius: 11px; color: #d3deef; padding: 8px 10px; font-size: 11px; }
button.launcher-category:hover, button.launcher-category.selected { background: rgba(134,166,212,.18); border-color: rgba(255,255,255,.13); }
button.launcher-app { background: rgba(255,255,255,.055); border: 1px solid rgba(255,255,255,.11); border-radius: 15px; color: #eaf0fa; padding: 10px 7px; min-width: 104px; min-height: 96px; }
button.launcher-app:hover { background: rgba(255,255,255,.13); border-color: rgba(255,255,255,.24); box-shadow: 0 6px 18px rgba(0,0,0,.20); }
.launcher-app-name { color: #eaf0fa; font-size: 10px; }
.launcher-quick { background: rgba(255,255,255,.075); border: 1px solid rgba(255,255,255,.13); border-radius: 11px; color: #e4ecf8; padding: 7px 10px; font-size: 10px; }
#switcher-shell { background-image: linear-gradient(to bottom, rgba(42,52,70,.97), rgba(19,26,40,.97)); border: 1px solid rgba(255,255,255,.17); border-radius: 23px; padding: 16px; box-shadow: 0 22px 65px rgba(0,0,0,.53); }
button.switcher-card { background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.13); border-radius: 15px; color: #eaf0fa; padding: 12px; min-width: 115px; min-height: 105px; }
button.switcher-card.selected { background: rgba(133,167,213,.24); border-color: rgba(155,190,237,.63); box-shadow: 0 0 0 2px rgba(125,164,217,.15); }
#overview-backdrop { background: rgba(0,0,0,.62); }
#overview-shell { background-image: linear-gradient(to bottom, rgba(39,49,67,.985), rgba(17,24,39,.985)); border: 1px solid rgba(255,255,255,.18); border-radius: 27px; padding: 20px; box-shadow: 0 28px 90px rgba(0,0,0,.60), inset 0 1px 0 rgba(255,255,255,.12); }
.overview-title { color: #f0f5fc; font-size: 22px; font-weight: bold; }
.overview-caption { color: rgba(225,234,248,.60); font-size: 10px; }
entry.overview-search { background: rgba(0,0,0,.24); border: 1px solid rgba(255,255,255,.14); border-radius: 14px; padding: 10px 13px; color: #f3f6fc; font-size: 13px; }
button.overview-card { background: rgba(255,255,255,.065); border: 1px solid rgba(255,255,255,.14); border-radius: 17px; color: #eaf0fa; padding: 8px; min-width: 220px; min-height: 165px; box-shadow: 0 5px 16px rgba(0,0,0,.18); }
button.overview-card:hover { background: rgba(255,255,255,.14); border-color: rgba(163,190,228,.48); box-shadow: 0 10px 28px rgba(0,0,0,.28); }
.overview-window-title { color: #eef3fb; font-size: 11px; font-weight: bold; }
.overview-window-meta { color: rgba(226,234,248,.58); font-size: 9px; }
.overview-preview { background: rgba(0,0,0,.22); border: 1px solid rgba(255,255,255,.12); border-radius: 10px; }
button.overview-close { background: rgba(255,255,255,.09); border: 1px solid rgba(255,255,255,.15); border-radius: 10px; color: #edf2fb; padding: 6px 9px; }


/* Veyra 0.7.1: compact, stable task targets; no hover geometry changes. */
#launcher-shell { border-radius: 18px; padding: 15px; }
#overview-backdrop { background: rgba(8,11,18,.80); }
#overview-shell { background-image: none; background-color: rgba(30,35,46,.94); border: 1px solid rgba(255,255,255,.10); border-radius: 22px; padding: 22px; box-shadow: 0 24px 80px rgba(0,0,0,.45); }
.overview-title { color: #f3f5f8; font-size: 25px; }
.overview-caption { color: rgba(229,234,242,.68); }
button.overview-workspace { background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.12); border-radius: 12px; color: #edf1f7; padding: 7px 13px; font-size: 10px; }
button.overview-workspace:hover, button.overview-workspace.active { background: #e95420; border-color: #e95420; color: white; }
button.overview-card { border-radius: 13px; min-height: 172px; }
button.overview-card:hover { border-color: rgba(233,84,32,.78); box-shadow: 0 12px 30px rgba(0,0,0,.34); }

"""

# Veyra 0.7.1 — stable compact layout: hover never resizes task widgets.
LIGHT_CSS += r"""
#topbar-shell { padding: 0 8px; border-radius: 0; }
button.topbar-button { min-height: 21px; padding: 1px 7px; border-radius: 7px; font-size: 10px; }
button.top-task { min-width: 72px; min-height: 22px; padding: 1px 6px; border-radius: 7px; font-size: 9px; }
button.top-task:hover, button.top-task.top-task-hover { background: rgba(91,132,195,.14); border-color: rgba(91,132,195,.28); box-shadow: none; }
button.top-task.active { background: rgba(91,132,195,.18); border-color: rgba(91,132,195,.34); box-shadow: inset 0 -2px 0 #e95420; }
#topbar-active { font-size: 9px; padding: 0 4px; }
#topbar-clock { font-size: 9px; padding: 0 4px; }
#dock-shell { border-radius: 12px 12px 0 0; padding: 0 4px; }
button.dock-item { min-width: 20px; min-height: 22px; border-radius: 8px; }
button.utility-button { min-width: 20px; min-height: 20px; padding: 1px 4px; }
#launcher-shell { border-radius: 15px; padding: 12px; }
button.launcher-app { min-width: 88px; min-height: 82px; padding: 7px 5px; }
button.launcher-category { padding: 6px 8px; }
button.power-menu-action { min-height: 32px; }
"""
DARK_CSS += r"""
#topbar-shell { padding: 0 8px; border-radius: 0; }
button.topbar-button { min-height: 21px; padding: 1px 7px; border-radius: 7px; font-size: 10px; }
button.top-task { min-width: 72px; min-height: 22px; padding: 1px 6px; border-radius: 7px; font-size: 9px; }
button.top-task:hover, button.top-task.top-task-hover { background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.22); box-shadow: none; }
button.top-task.active { background: rgba(255,255,255,.15); border-color: rgba(255,255,255,.22); box-shadow: inset 0 -2px 0 #e95420; }
#topbar-active { font-size: 9px; padding: 0 4px; }
#topbar-clock { font-size: 9px; padding: 0 4px; }
#dock-shell { border-radius: 12px 12px 0 0; padding: 0 4px; }
button.dock-item { min-width: 20px; min-height: 22px; border-radius: 8px; }
button.utility-button { min-width: 20px; min-height: 20px; padding: 1px 4px; }
#launcher-shell { border-radius: 15px; padding: 12px; }
button.launcher-app { min-width: 88px; min-height: 82px; padding: 7px 5px; }
button.launcher-category { padding: 6px 8px; }
button.power-menu-action { min-height: 32px; }
"""

# 0.9 clean compact pass: stable hit targets, restrained hover and a quieter right side.
CLEAN_CSS = r"""
#topbar-shell { padding: 0 8px; }
button.topbar-button { min-width: 25px; min-height: 24px; padding: 1px 6px; border-radius: 8px; }
button.top-task { min-width: 68px; min-height: 25px; padding: 1px 7px; border-radius: 7px; }
button.top-task:hover, button.top-task.top-task-hover { box-shadow: none; }
button.top-task.active { box-shadow: inset 0 -2px 0 #e95420; }
button.update-available { color: #e95420; border-color: rgba(233,84,32,.45); background: rgba(233,84,32,.12); }
#dock-shell { border-radius: 14px 14px 0 0; padding: 2px 7px 1px 7px; }
button.dock-item { min-width: 36px; min-height: 32px; padding: 0 2px; border-radius: 10px; }
button.dock-item:hover { border-color: rgba(255,255,255,.25); }
button.utility-button { min-width: 24px; min-height: 24px; border-radius: 8px; }
#workspace-track { border-radius: 10px; padding: 1px; }
button.workspace-card { min-width: 22px; min-height: 23px; border-radius: 8px; }
#dock-clock { font-size: 8px; }
#gpu-label { font-size: 8px; }
rubberband, .rubberband { background-color: rgba(105,166,255,.22); border: 1px solid rgba(115,177,255,.92); border-radius: 3px; }
"""
LIGHT_CSS += CLEAN_CSS
DARK_CSS += CLEAN_CSS

MEDIA_WIDGET_CSS = r"""
/* Compact dock spacing and purpose-built weather/music/launch surfaces. */
#dock-shell { padding-left: 4px; padding-right: 4px; }
button.dock-item { min-width: 28px; min-height: 27px; padding: 0; margin: 0; border-radius: 8px; }
#music-widget-shell { background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.20); border-radius: 10px; color: inherit; padding: 2px 5px; }
#music-widget-shell:hover { background: rgba(255,255,255,.20); }
.music-widget-label { font-size: 9px; font-weight: bold; }
.music-widget-time { font-size: 8px; opacity: .78; }
.music-control { min-width: 20px; min-height: 20px; padding: 0; border-radius: 6px; background: transparent; border: 0; }
.music-control:hover { background: rgba(255,255,255,.18); }
.music-progress trough { min-height: 3px; border-radius: 4px; background: rgba(120,130,145,.28); }
.music-progress highlight { min-height: 3px; border-radius: 4px; background: #e95420; }
.music-progress slider { min-width: 8px; min-height: 8px; margin: -3px; border-radius: 8px; }
button.task-menu { min-width: 20px; min-height: 24px; padding: 0 2px; border-radius: 7px; background: transparent; border: 1px solid transparent; font-size: 12px; }
button.task-menu:hover { background: rgba(255,255,255,.20); border-color: rgba(255,255,255,.28); }
#weather-float-shell { background-image: linear-gradient(135deg, rgba(255,255,255,.96), rgba(226,237,251,.92)); border: 1px solid rgba(255,255,255,.98); border-radius: 13px; padding: 3px 8px; box-shadow: 0 7px 22px rgba(20,35,58,.22); }
button.weather-float-button { background: transparent; border: 0; border-radius: 10px; padding: 1px 2px; color: #20344f; }
button.weather-float-button:hover { background: rgba(88,126,180,.12); }
.weather-float-temp { color: #243a57; font-size: 12px; font-weight: bold; }
#launch-feedback { background-image: linear-gradient(145deg, rgba(255,255,255,.93), rgba(218,229,247,.88)); border: 1px solid rgba(255,255,255,.98); border-radius: 15px; padding: 7px; box-shadow: 0 8px 26px rgba(14,26,45,.28); }
"""
LIGHT_CSS += MEDIA_WIDGET_CSS
DARK_CSS += MEDIA_WIDGET_CSS



def launch_detached(command: list[str]) -> bool:
    try:
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except (FileNotFoundError, OSError):
        return False


def run(command: list[str], timeout: float = 1.5) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def load_json(path: Path, default: Any) -> Any:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps(default, indent=2, ensure_ascii=False), encoding="utf-8")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json(path: Path, data: Any) -> None:
    """Atomically save JSON using a unique same-directory temporary file.

    Forge, Wallpaper and the shell share settings.json. A fixed `.tmp` name
    allowed two processes to overwrite each other's staging file. Unique temp
    names plus fsync keep readers from seeing a truncated JSON document.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def system_prefers_dark() -> bool:
    # Prefer the live GTK hint when a desktop environment publishes one.
    try:
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            preferred = gtk_settings.get_property("gtk-application-prefer-dark-theme")
            if preferred is True:
                return True
    except Exception:
        pass
    result = run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"])
    if result:
        scheme = result.stdout.casefold()
        if "prefer-dark" in scheme:
            return True
        if "prefer-light" in scheme:
            return False
    result = run(["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName"])
    theme = result.stdout.casefold() if result else ""
    if not theme:
        try:
            gtk_settings = Gtk.Settings.get_default()
            theme = str(gtk_settings.get_property("gtk-theme-name") or "").casefold() if gtk_settings else ""
        except Exception:
            theme = ""
    return any(token in theme for token in ("dark", "night", "noir"))


def detect_theme(settings: dict[str, Any]) -> str:
    choice = settings.get("theme", "system")
    if choice == "dark":
        return "dark"
    if choice == "light":
        return "light"
    return "dark" if system_prefers_dark() else "light"


_APP_STYLE_PROVIDER = None
_APP_BASE_CSS = ""
_VEYRA_ICON_THEME = None


def _rgb_css(hue: float, saturation: float = .72, value: float = .92, alpha: float = .78) -> str:
    red, green, blue = colorsys.hsv_to_rgb((hue % 360) / 360.0, saturation, value)
    return f"rgba({int(red*255)},{int(green*255)},{int(blue*255)},{alpha:.2f})"


def apply_panel_appearance(settings: dict[str, Any], hue: float = 0.0) -> None:
    # Apply one of the built-in panel palettes without restarting GTK.
    if _APP_STYLE_PROVIDER is None:
        return
    style = str(settings.get("panel_style", "liquid"))
    if style == "liquid":
        extra = ""
    elif style == "graphite":
        extra = "\n".join([
            '#topbar-shell { background-color: rgba(22,25,32,.985); background-image: linear-gradient(to bottom, rgba(48,53,64,.98), rgba(22,25,33,.98)); }',
            '#dock-shell { background-image: linear-gradient(to bottom, rgba(54,60,72,.94), rgba(24,28,38,.94)); border-color: rgba(255,255,255,.24); }'])
    elif style == "frost":
        extra = "\n".join([
            '#topbar-shell { background-color: rgba(224,238,250,.985); background-image: linear-gradient(to bottom, rgba(250,254,255,.98), rgba(197,218,237,.97)); }',
            '#dock-shell { background-image: linear-gradient(to bottom, rgba(246,251,255,.92), rgba(190,214,238,.88)); border-color: rgba(255,255,255,.98); }'])
    elif style == "aurora":
        extra = "\n".join([
            '#topbar-shell { background-color: rgba(25,31,53,.98); background-image: linear-gradient(to right, rgba(32,57,79,.98), rgba(62,43,91,.98), rgba(28,66,74,.98)); }',
            '#dock-shell { background-image: linear-gradient(to right, rgba(74,120,139,.88), rgba(110,84,143,.87), rgba(55,117,112,.88)); border-color: rgba(230,250,255,.54); }'])
    elif style == "sunset":
        extra = "\n".join([
            '#topbar-shell { background-color: rgba(54,30,42,.98); background-image: linear-gradient(to right, rgba(91,49,67,.98), rgba(170,77,76,.98), rgba(227,125,72,.98)); }',
            '#dock-shell { background-image: linear-gradient(to right, rgba(232,142,116,.90), rgba(180,92,111,.90), rgba(112,72,112,.90)); border-color: rgba(255,235,224,.70); }'])
    elif style == "emerald":
        extra = "\n".join([
            '#topbar-shell { background-color: rgba(17,45,43,.98); background-image: linear-gradient(to right, rgba(23,75,68,.98), rgba(31,102,90,.98)); }',
            '#dock-shell { background-image: linear-gradient(to bottom, rgba(94,169,143,.90), rgba(31,99,87,.91)); border-color: rgba(225,255,244,.55); }'])
    elif style == "custom":
        color = str(settings.get("panel_custom_color", "#6587bd"))
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = "#6587bd"
        red, green, blue = (int(color[i:i+2], 16) for i in (1, 3, 5))
        tint = f"rgba({red},{green},{blue},.88)"
        darker = f"rgba({int(red*.54)},{int(green*.54)},{int(blue*.54)},.94)"
        extra = (f"#topbar-shell {{ background-image: linear-gradient(to right, {darker}, {tint}); background-color: {darker}; }}\n"
                 f"#dock-shell {{ background-image: linear-gradient(to bottom, {tint}, {darker}); border-color: rgba(255,255,255,.55); }}")
    elif style == "rainbow":
        c1 = _rgb_css(hue, .78, .92, .92)
        c2 = _rgb_css(hue + 115, .73, .86, .90)
        c3 = _rgb_css(hue + 235, .76, .90, .92)
        c4 = _rgb_css(hue + 300, .68, .90, .92)
        extra = (f'#topbar-shell {{ background-color: rgba(31,35,48,.94); background-image: linear-gradient(to right, {c1}, {c2}, {c3}, {c4}); border: 0; border-radius: 0; }}\n'
                 f'#dock-shell {{ background-image: linear-gradient(to right, {c1}, {c2}, {c3}, {c4}); border-color: rgba(255,255,255,.56); }}\n'
                 'button.topbar-button, button.utility-button { background: rgba(255,255,255,.20); border-color: rgba(255,255,255,.35); }')
    else:
        extra = ""
    try:
        _APP_STYLE_PROVIDER.load_from_data((_APP_BASE_CSS + "\n" + extra).encode("utf-8"))
    except GLib.Error as exc:
        print(f"Veyra Shell: nie udało się zastosować palety panelu: {exc}", file=sys.stderr)


def add_css(theme: str, settings: dict[str, Any] | None = None) -> None:
    global _APP_STYLE_PROVIDER, _APP_BASE_CSS
    if _APP_STYLE_PROVIDER is not None:
        try:
            Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), _APP_STYLE_PROVIDER)
        except Exception:
            pass
    _APP_STYLE_PROVIDER = Gtk.CssProvider()
    _APP_BASE_CSS = DARK_CSS if theme == "dark" else LIGHT_CSS
    try:
        _APP_STYLE_PROVIDER.load_from_data(_APP_BASE_CSS.encode("utf-8"))
    except GLib.Error as exc:
        print(f"Veyra Shell: błąd CSS ({exc}); używam bezpiecznego stylu zastępczego.", file=sys.stderr)
        _APP_BASE_CSS = '* { font-family: "Inter", "Noto Sans", sans-serif; }\nwindow, window.background { background: transparent; }\n'
        _APP_STYLE_PROVIDER.load_from_data(_APP_BASE_CSS.encode("utf-8"))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), _APP_STYLE_PROVIDER, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    apply_panel_appearance(settings or DEFAULT_SETTINGS, 0.0)


def app_icon_pixbuf(icon, size: int = 48):
    """Render a Gio.Icon through Veyra's selected icon theme when possible."""
    theme = _VEYRA_ICON_THEME or Gtk.IconTheme.get_default()
    if icon is None:
        return icon_pixbuf("application-x-executable", size)
    try:
        info = theme.lookup_by_gicon(icon, size, Gtk.IconLookupFlags.FORCE_SIZE)
        if info:
            return info.load_icon()
    except Exception:
        pass
    return icon_pixbuf("application-x-executable", size)


def remove_glib_source(source_id: int | None) -> bool:
    """Remove a GLib source only while it is still attached to the default context.

    Calling GLib.source_remove() with an already-completed timeout ID emits a
    GLib critical warning. Looking up the source first makes teardown idempotent.
    """
    if not source_id:
        return False
    try:
        source = GLib.MainContext.default().find_source_by_id(int(source_id))
        if source is None:
            return False
        source.destroy()
        return True
    except Exception:
        return False


def menu_popup(menu: Gtk.Menu, widget: Gtk.Widget, event=None) -> None:
    """Open context menus at the pointer; keep dock auto-hide suspended while open."""
    top = widget.get_toplevel()
    if hasattr(top, "_schedule_hide"):
        menu.connect("deactivate", lambda *_: GLib.timeout_add(220, top._schedule_hide))
    menu.show_all()
    current_event = event
    owns_event = False
    if current_event is None:
        try:
            current_event = Gtk.get_current_event()
            owns_event = current_event is not None
        except Exception:
            current_event = None
    try:
        if current_event is not None and hasattr(menu, "popup_at_pointer"):
            menu.popup_at_pointer(current_event)
        else:
            menu.popup_at_widget(widget, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)
    finally:
        # Signal callback events are borrowed from GTK; only free the copy returned
        # by gtk_get_current_event(). Freeing a borrowed event can break later menus.
        if owns_event and current_event is not None:
            try:
                current_event.free()
            except Exception:
                pass


def wnck_timestamp() -> int:
    """Return a valid X11 event timestamp for libwnck activation calls."""
    try:
        return int(Gtk.get_current_event_time() or Gdk.CURRENT_TIME)
    except Exception:
        return int(Gdk.CURRENT_TIME)


def reorder_task_keys(displayed_keys, source, destination=None, after=False):
    """Return a reordered copy of the visible task keys, or None for an invalid drop."""
    ordered = list(dict.fromkeys(str(key) for key in displayed_keys))
    source = str(source)
    if source not in ordered:
        return None
    ordered.remove(source)
    if destination is None:
        insert_at = len(ordered)
    else:
        destination = str(destination)
        if destination not in ordered:
            return None
        insert_at = ordered.index(destination) + (1 if after else 0)
    ordered.insert(insert_at, source)
    return ordered


def setup_reorder_drag(widget: Gtk.Widget, payload: str, callback, *, source_enabled: bool = True, defer_source: bool = False) -> None:
    """Enable same-process drag/drop; optionally wait for the pointer threshold so buttons still click normally."""
    try:
        targets = [Gtk.TargetEntry.new("application/x-macdockglass-item", Gtk.TargetFlags.SAME_APP, 0)]
        if source_enabled and not defer_source:
            widget.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, targets, Gdk.DragAction.MOVE)

            def native_drag_begin(target, *_args):
                target._veyra_drag_suppress_click = True

            def native_drag_end(target, *_args):
                # Gtk.Button may emit "clicked" after a completed native drag.
                # Suppress that release so a reordered dock icon/window is not activated.
                GLib.timeout_add(350, lambda: (setattr(target, "_veyra_drag_suppress_click", False), False)[1])

            widget.connect("drag-begin", native_drag_begin)
            widget.connect("drag-end", native_drag_end)
            widget.connect("drag-failed", lambda target, *_args: (native_drag_end(target), False)[1])
        elif source_enabled:
            # Start a drag only after a real pointer movement. A normal press/release
            # therefore remains a normal Gtk.Button click (activate/minimize window).
            widget.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK
                | Gdk.EventMask.BUTTON_RELEASE_MASK
                | Gdk.EventMask.POINTER_MOTION_MASK
            )
            widget._veyra_drag_origin = None

            def remember_press(_target, event):
                if event.button == 1:
                    widget._veyra_drag_origin = (float(event.x_root), float(event.y_root))
                return False

            def maybe_begin_drag(target, event):
                origin = getattr(target, "_veyra_drag_origin", None)
                if origin is None or not (event.state & Gdk.ModifierType.BUTTON1_MASK):
                    return False
                try:
                    settings = Gtk.Settings.get_default()
                    threshold = int(settings.get_property("gtk-dnd-drag-threshold")) if settings else 8
                except Exception:
                    threshold = 8
                dx = float(event.x_root) - origin[0]
                dy = float(event.y_root) - origin[1]
                if (dx * dx + dy * dy) < max(4, threshold) ** 2:
                    return False
                target._veyra_drag_origin = None
                target._veyra_drag_suppress_click = True
                try:
                    Gtk.drag_begin_with_coordinates(
                        target, targets, Gdk.DragAction.MOVE, 1, event,
                        int(event.x), int(event.y),
                    )
                    return True
                except Exception as exc:
                    print(f"Veyra Shell: nie udało się rozpocząć przeciągania karty: {exc}", file=sys.stderr)
                    return False

            def clear_press(target, _event):
                target._veyra_drag_origin = None
                return False

            def finish_drag(target, *_args):
                target._veyra_drag_origin = None
                # Gtk.Button can see the final release after the drag-end signal;
                # suppress that synthetic click briefly so a moved window is not
                # immediately activated back on its original workspace.
                GLib.timeout_add(300, lambda: (setattr(target, "_veyra_drag_suppress_click", False), False)[1])

            widget.connect("button-press-event", remember_press)
            widget.connect("motion-notify-event", maybe_begin_drag)
            widget.connect("button-release-event", clear_press)
            widget.connect("drag-end", finish_drag)
            widget.connect("drag-failed", lambda target, *_args: (finish_drag(target), False)[1])
        if source_enabled:
            widget.connect("drag-data-get", lambda _w, _ctx, selection, _info, _time, value=payload: selection.set_text(value, -1))
        widget.drag_dest_set(Gtk.DestDefaults.ALL, targets, Gdk.DragAction.MOVE)

        def drag_motion(target, context, _x, _y, event_time):
            target.get_style_context().add_class("drop-target")
            context.drag_status(Gdk.DragAction.MOVE, event_time)
            return True

        def drag_leave(target, *_args):
            target.get_style_context().remove_class("drop-target")

        def received(target, context, x, _y, selection, _info, event_time, destination=payload):
            target.get_style_context().remove_class("drop-target")
            source = selection.get_text() or ""
            dock_pair = source.startswith("dock:") and destination.startswith("dock:")
            task_pair = source.startswith("task:") and destination.startswith("task:")
            task_row_drop = source.startswith("task:") and destination == "task-row"
            workspace_drop = source.startswith("task:") and destination.startswith("workspace:")
            success = bool(source and source != destination and (dock_pair or task_pair or task_row_drop or workspace_drop))
            after = x >= max(1, target.get_allocated_width()) / 2
            if success:
                def apply_drop():
                    try:
                        callback(source, destination, after)
                    except Exception as exc:
                        print(f"Veyra Shell: nie udało się przesunąć elementu: {exc}", file=sys.stderr)
                    return False
                GLib.idle_add(apply_drop)
            try:
                Gtk.drag_finish(context, success, False, event_time)
            except Exception:
                pass

        widget.connect("drag-motion", drag_motion)
        widget.connect("drag-leave", drag_leave)
        widget.connect("drag-data-received", received)
        if source_enabled:
            suffix = " · złap i przeciągnij, aby zmienić kolejność lub pulpit"
        elif payload == "task-row":
            suffix = " · upuść kartę tutaj, aby przenieść ją na koniec paska"
        else:
            suffix = " · upuść kartę z górnego paska, aby przenieść tu okno"
        widget.set_tooltip_text((widget.get_tooltip_text() or "") + suffix)
    except Exception as exc:
        print(f"Veyra Shell: przeciąganie elementu niedostępne: {exc}", file=sys.stderr)


@lru_cache(maxsize=128)
def icon_pixbuf(icon_name: str, size: int = 64):
    theme = _VEYRA_ICON_THEME or Gtk.IconTheme.get_default()
    for name in (icon_name, "application-x-executable"):
        try:
            info = theme.lookup_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
            if info:
                return info.load_icon()
        except Exception:
            continue
    return None


def rounded_rectangle(cr, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()



def version_key_safe(value):
    try:
        return version_key(value)
    except Exception:
        return None

def is_borderless_fullscreen_geometry(x, y, width, height, monitor_geometries, tolerance=8, minimum_coverage=0.97):
    """Test a window against every monitor; also used by headless regression tests."""
    try:
        x, y, width, height = (int(value) for value in (x, y, width, height))
    except (TypeError, ValueError):
        return False
    if width <= 0 or height <= 0:
        return False
    for monitor in monitor_geometries or ():
        try:
            mx, my, mw, mh = (
                int(monitor.x), int(monitor.y), int(monitor.width), int(monitor.height)
            )
        except (AttributeError, TypeError, ValueError):
            try:
                mx, my, mw, mh = (int(value) for value in monitor)
            except (TypeError, ValueError):
                continue
        if mw <= 0 or mh <= 0:
            continue
        left = max(x, mx)
        top = max(y, my)
        right = min(x + width, mx + mw)
        bottom = min(y + height, my + mh)
        covered = max(0, right - left) * max(0, bottom - top)
        coverage = covered / max(1, mw * mh)
        dimensions_match = width >= mw - tolerance and height >= mh - tolerance
        if coverage >= minimum_coverage and dimensions_match:
            return True
    return False


def group_windows_by_workspace(windows, workspace_count, allowed_types):
    """Group eligible Wnck windows in one pass instead of rescanning per workspace."""
    count = max(0, int(workspace_count))
    grouped = [[] for _ in range(count)]
    for window in windows or ():
        try:
            if window.is_skip_tasklist() or window.get_window_type() not in allowed_types:
                continue
            workspace = window.get_workspace()
            if workspace is None:
                continue
            index = int(workspace.get_number())
            if 0 <= index < count:
                grouped[index].append(window)
        except Exception:
            continue
    return grouped


class WorkspaceTransition:
    """Animate workspace feedback inside the existing panels only.

    Earlier builds created a fullscreen transparent toplevel for this effect.
    Some X11 compositors did not honour its empty input shape, making the whole
    desktop feel unclickable. This implementation never creates an overlay.
    """
    def __init__(self, app: "MacDockApp"):
        self.app = app
        self.frame_source: int | None = None

    def play(self, index: int, direction: int = 1, workspace_name: str | None = None) -> None:
        if self.app.settings.get("reduced_motion"):
            return
        label = getattr(getattr(self.app, "topbar", None), "workspace_label", None)
        if label is not None:
            arrow = "‹" if direction < 0 else "›"
            label.set_text(f"{arrow}  PULPIT {index + 1}")
            label.set_opacity(0.40)
            label.set_margin_start(10 if direction > 0 else 0)
            if self.frame_source is not None:
                remove_glib_source(self.frame_source)
                self.frame_source = None
            started = time.monotonic()
            def pulse_label():
                if label.get_parent() is None:
                    self.frame_source = None
                    return False
                progress = min(1.0, (time.monotonic() - started) / 0.30)
                eased = 1.0 - pow(1.0 - progress, 3)
                label.set_opacity(0.40 + 0.60 * eased)
                label.set_margin_start(max(0, int(10 * (1.0 - eased))))
                if progress >= 1.0:
                    label.set_text(f"PULPIT {index + 1}")
                    label.set_opacity(1.0)
                    label.set_margin_start(0)
                    self.frame_source = None
                    return False
                return True
            self.frame_source = GLib.timeout_add(16, pulse_label)

        # Pulse the active workspace chip in the dock; the animation is confined
        # to an existing clickable widget and cannot intercept desktop input.
        def pulse_chip():
            try:
                switcher = self.app.dock.workspace_switcher
                switcher.refresh()
                buttons = switcher.get_children()
                if 0 <= index < len(buttons):
                    switcher._animate_active(buttons[index])
            except Exception:
                pass
            return False
        GLib.timeout_add(100, pulse_chip)

    def hide(self):
        if self.frame_source is not None:
            remove_glib_source(self.frame_source)
            self.frame_source = None

    def destroy(self):
        self.hide()


class WorkspaceSwitcher(Gtk.Box):
    """Compact workspace strip with explicit add and active-workspace actions."""
    def __init__(self, app: "MacDockApp"):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.app = app
        self.set_name("workspace-track")
        self.buttons: list[Gtk.Button] = []
        self.last_active = None
        self._refresh_source = None
        self._workspace_action_pending = False
        self._render_signature = None
        self.more_button = None
        screen = app.wnck_screen
        for signal_name in ("active-workspace-changed", "workspace-created", "workspace-destroyed", "window-opened", "window-closed"):
            screen.connect(signal_name, self.schedule_refresh)
        self.refresh()

    def schedule_refresh(self, *_args):
        # Coalesce bursts of Wnck notifications; enumerate windows after signal dispatch.
        if self._refresh_source is None:
            self._refresh_source = GLib.timeout_add(120, self._run_scheduled_refresh)
        return False

    def _run_scheduled_refresh(self):
        self._refresh_source = None
        self.refresh()
        return False

    def refresh(self, *_args):
        spaces = list(self.app.wnck_screen.get_workspaces() or [])
        active = self.app.wnck_screen.get_active_workspace()
        all_windows = self.app.wnck_screen.get_windows() or []
        allowed_types = (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG, Wnck.WindowType.UTILITY)
        windows_by_workspace = group_windows_by_workspace(all_windows, len(spaces), allowed_types)

        workspace_data = []
        for index, workspace in enumerate(spaces):
            workspace_name = workspace.get_name() or f"Pulpit {index + 1}"
            wins = windows_by_workspace[index]
            window_ids = []
            for win in wins:
                try:
                    window_ids.append(int(win.get_xid()))
                except Exception:
                    window_ids.append(id(win))
            workspace_data.append((workspace, workspace_name, wins, tuple(window_ids)))

        signature = tuple((name, ids) for _workspace, name, _wins, ids in workspace_data)
        active_changed = active is not None and active != self.last_active
        self.last_active = active
        active_index = None
        if active is not None:
            try:
                active_index = int(active.get_number())
            except Exception:
                active_index = None

        # A workspace switch does not change window membership. Reuse the
        # existing GTK tree and only toggle the active class/menu in that case.
        if signature == self._render_signature and len(self.buttons) == len(spaces):
            for index, button in enumerate(self.buttons):
                is_active = index == active_index
                context = button.get_style_context()
                was_active = context.has_class("active")
                if is_active != was_active:
                    if is_active:
                        context.add_class("active")
                        if active_changed and not self.app.settings.get("reduced_motion"):
                            self._animate_active(button)
                    else:
                        context.remove_class("active")
            if self.more_button is not None:
                self.more_button.set_sensitive(bool(spaces) and not self._workspace_action_pending)
                if spaces and active_index is not None:
                    self.more_button.set_popup(self._build_workspace_menu(active_index))
            return False

        self._render_signature = signature
        for child in self.get_children():
            self.remove(child)
        self.buttons = []
        self.more_button = None
        scale = self.app.dock_scale_factor()

        for index, (workspace, workspace_name, wins, _window_ids) in enumerate(workspace_data):
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_size_request(max(20, round(26 * scale)), max(22, round(28 * scale)))
            button.get_style_context().add_class("workspace-card")
            if index == active_index:
                button.get_style_context().add_class("active")
                if active_changed and not self.app.settings.get("reduced_motion"):
                    self._animate_active(button)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            number = Gtk.Label(label=str(index + 1))
            number.get_style_context().add_class("workspace-number")
            box.pack_start(number, False, False, 0)
            mini = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=1)
            mini.get_style_context().add_class("workspace-mini")
            for win in wins[:3]:
                try:
                    pix = win.get_mini_icon() or win.get_icon()
                    if pix:
                        size = max(8, round(11 * scale))
                        mini.pack_start(Gtk.Image.new_from_pixbuf(
                            pix.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
                        ), False, False, 0)
                except Exception:
                    pass
            if len(wins) > 3:
                mini.pack_start(Gtk.Label(label=f"+{len(wins)-3}"), False, False, 0)
            if not wins:
                mini.pack_start(Gtk.Label(label="·"), False, False, 0)
            box.pack_start(mini, False, False, 0)
            button.add(box)
            button.set_tooltip_text(
                f"{workspace_name} · {len(wins)} otwartych okien · kliknij, aby przełączyć; prawy klik otwiera opcje"
            )
            button.connect("clicked", lambda _b, ws=workspace: ws.activate(wnck_timestamp()))
            button.connect("button-press-event", self._button_press, index)
            setup_reorder_drag(
                button,
                f"workspace:{index}",
                lambda source, destination, after=False: getattr(self.app, "topbar", None)
                and self.app.topbar.handle_task_drag_drop(source, destination, after),
                source_enabled=False,
            )
            self.buttons.append(button)
            self.pack_start(button, False, False, 0)

        add = Gtk.Button(label="+")
        add.set_relief(Gtk.ReliefStyle.NONE)
        add.get_style_context().add_class("workspace-action")
        add.set_tooltip_text("Dodaj obszar roboczy")
        add.set_sensitive(not self._workspace_action_pending and len(spaces) < 32)
        add.connect("clicked", lambda *_: self._add_workspace())
        self.pack_start(add, False, False, 0)

        more = Gtk.MenuButton(label="⋯")
        more.set_relief(Gtk.ReliefStyle.NONE)
        more.get_style_context().add_class("workspace-action")
        more.set_tooltip_text("Opcje aktywnego obszaru roboczego")
        more.set_sensitive(bool(spaces) and not self._workspace_action_pending)
        if spaces and active_index is not None:
            more.set_popup(self._build_workspace_menu(active_index))
        self.more_button = more
        self.pack_start(more, False, False, 0)
        self.show_all()

    @staticmethod
    def _animate_active(button):
        """Give feedback without moving or bouncing the workspace chip."""
        context = button.get_style_context()
        context.add_class("workspace-feedback")
        source_id = GLib.timeout_add(240, lambda: (context.remove_class("workspace-feedback"), False)[1])
        button.connect("destroy", lambda *_: remove_glib_source(source_id))

    def _active_workspace_menu(self, button):
        spaces = self.app.wnck_screen.get_workspaces() or []
        if spaces:
            self._show_workspace_menu(button, self.app._workspace_index())
        return False

    def _button_press(self, widget, event, index):
        if event.button != 3:
            return False
        self._show_workspace_menu(widget, index, event)
        return True

    def _build_workspace_menu(self, index):
        spaces = self.app.wnck_screen.get_workspaces() or []
        if not spaces:
            return Gtk.Menu()
        index = max(0, min(int(index), len(spaces) - 1))
        menu = Gtk.Menu()
        add = Gtk.MenuItem(label="Dodaj obszar roboczy")
        add.connect("activate", lambda *_: self._add_workspace())
        menu.append(add)
        rename = Gtk.MenuItem(label=f"Zmień nazwę pulpitu {index + 1}…")
        rename.connect("activate", lambda *_: self._rename_workspace(index))
        menu.append(rename)
        remove = Gtk.MenuItem(label=f"Usuń pulpit {index + 1}…")
        remove.set_sensitive(len(spaces) > 1 and not self._workspace_action_pending)
        remove.connect("activate", lambda *_: self._delete_workspace(index))
        menu.append(remove)
        menu.show_all()
        return menu

    def _show_workspace_menu(self, widget, index, event=None):
        menu_popup(self._build_workspace_menu(index), widget, event)

    def _set_workspace_action_pending(self, pending: bool):
        self._workspace_action_pending = bool(pending)
        self.schedule_refresh()
        if pending:
            GLib.timeout_add(350, lambda: (setattr(self, "_workspace_action_pending", False), self.schedule_refresh(), False)[2])

    def _add_workspace(self):
        if self._workspace_action_pending:
            return False
        spaces = self.app.wnck_screen.get_workspaces() or []
        if len(spaces) >= 32:
            self.app.notify("Osiągnięto limit 32 obszarów roboczych.")
            return False
        try:
            self._set_workspace_action_pending(True)
            self.app.wnck_screen.change_workspace_count(len(spaces) + 1)
            self.schedule_refresh()
            return True
        except Exception as exc:
            self._workspace_action_pending = False
            self.app.notify(f"Nie udało się dodać pulpitu: {exc}")
            self.schedule_refresh()
            return False

    def _delete_workspace(self, index):
        spaces = list(self.app.wnck_screen.get_workspaces() or [])
        if len(spaces) <= 1:
            self.app.notify("Veyra musi mieć co najmniej jeden obszar roboczy.")
            return False
        if not 0 <= index < len(spaces) or self._workspace_action_pending:
            return False
        workspace_name = spaces[index].get_name() or f"Pulpit {index + 1}"
        confirmed = confirm_action(
            self.app.dock,
            "Usunąć obszar roboczy?",
            f"Czy na pewno chcesz usunąć „{workspace_name}”? Okna zostaną przeniesione do sąsiedniego obszaru roboczego.",
            "Usuń obszar",
        )
        if not confirmed:
            return False

        screen = self.app.wnck_screen
        active = screen.get_active_workspace()
        try:
            active_index = spaces.index(active)
        except ValueError:
            active_index = 0
        last_index = len(spaces) - 1
        destination_index = index - 1 if index > 0 else min(1, last_index)
        windows = list(screen.get_windows() or [])
        moved_windows = []
        workspace_names = [workspace.get_name() for workspace in spaces]

        try:
            self._set_workspace_action_pending(True)
            # Keep windows from the removed workspace. Later workspaces slide one slot left.
            for window in windows:
                source_workspace = window.get_workspace()
                if source_workspace not in spaces:
                    continue
                source_index = spaces.index(source_workspace)
                target_index = None
                if source_index == index:
                    target_index = destination_index
                elif source_index > index:
                    target_index = source_index - 1
                if target_index is not None and target_index != source_index:
                    window.move_to_workspace(spaces[target_index])
                    moved_windows.append((window, source_workspace))

            if active_index == index:
                next_active_index = index - 1 if index > 0 else 0
            elif active_index > index:
                next_active_index = active_index - 1
            else:
                next_active_index = active_index
            spaces[max(0, min(next_active_index, last_index))].activate(wnck_timestamp())

            # Carry names along with the workspace contents being shifted.
            for target_index in range(index, last_index):
                next_name = workspace_names[target_index + 1]
                if next_name and hasattr(spaces[target_index], "change_name"):
                    spaces[target_index].change_name(next_name)
            screen.change_workspace_count(len(spaces) - 1)
            self.schedule_refresh()
            return True
        except Exception as exc:
            # Roll back moved windows and names if the workspace count cannot change.
            for window, original_workspace in reversed(moved_windows):
                try:
                    window.move_to_workspace(original_workspace)
                except Exception:
                    pass
            for workspace, original_name in zip(spaces, workspace_names):
                if original_name and hasattr(workspace, "change_name"):
                    try:
                        workspace.change_name(original_name)
                    except Exception:
                        pass
            if active is not None:
                try:
                    active.activate(wnck_timestamp())
                except Exception:
                    pass
            self._workspace_action_pending = False
            self.app.notify(f"Nie udało się usunąć pulpitu: {exc}")
            self.schedule_refresh()
            return False

    def _rename_workspace(self, index):
        spaces = self.app.wnck_screen.get_workspaces() or []
        if index >= len(spaces):
            return
        dialog = _new_modal_dialog("Nazwa obszaru roboczego", self.app.dock)
        dialog.add_button("Anuluj", Gtk.ResponseType.CANCEL)
        dialog.add_button("Zapisz", Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_text(spaces[index].get_name() or f"Pulpit {index + 1}")
        entry.set_margin_top(12)
        entry.set_margin_bottom(12)
        entry.set_margin_start(14)
        entry.set_margin_end(14)
        dialog.connect("destroy", lambda *_: self.app.dock._schedule_hide())
        dialog.get_content_area().pack_start(entry, True, True, 0)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            try:
                new_name = entry.get_text().strip() or f"Pulpit {index + 1}"
                if hasattr(spaces[index], "change_name"):
                    spaces[index].change_name(new_name)
                elif hasattr(spaces[index], "set_name"):
                    spaces[index].set_name(new_name)
                self.refresh()
            except Exception:
                pass
        dialog.destroy()


class DockIcon(Gtk.Button):
    def __init__(self, item: dict[str, Any], app: "MacDockApp"):
        super().__init__()
        self.item = item
        self.app = app
        self.base_size = max(18, min(32, round(int(app.settings.get("dock_icon_size", 24)) * app.dock_scale_factor())))
        self.hover = False
        self.anim_started = 0.0
        self._animation_source = None
        self._launch_pulse_source = None
        self._active_state = None
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("dock-item")
        self.set_tooltip_text(item.get("name", "Aplikacja"))
        cell_size = max(30, round(34 * app.dock_scale_factor()))
        self.set_size_request(cell_size, cell_size)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.image = Gtk.Image()
        self.source_pixbuf = icon_pixbuf(str(item.get("icon", "application-x-executable")), 96)
        self._scaled_icon_cache = {}
        if self.source_pixbuf:
            self._set_icon_size(self.base_size)
        else:
            self.image.set_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
            self.image.set_pixel_size(self.base_size)
        self.image.set_size_request(self.base_size, self.base_size)
        self.image.set_halign(Gtk.Align.CENTER)
        self.image.set_valign(Gtk.Align.CENTER)
        box.set_margin_bottom(2)
        box.pack_start(self.image, True, True, 0)
        self.indicator = Gtk.Label(label="•")
        self.indicator.get_style_context().add_class("dock-indicator")
        self.indicator.set_no_show_all(True)
        box.pack_start(self.indicator, False, False, 0)
        self.add(box)
        self.connect("enter-notify-event", self._enter)
        self.connect("leave-notify-event", self._leave)
        self.connect("clicked", self._clicked)
        self.connect("button-press-event", self._button_press)
        self.connect("scroll-event", self.app.on_dock_scroll)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        setup_reorder_drag(self, "dock:" + self.app.launcher_key(item), self.app.handle_drag_drop)

    def _set_icon_size(self, size: int):
        size = max(1, min(64, int(size)))
        self.image.set_size_request(size, size)
        if self.source_pixbuf:
            scaled = self._scaled_icon_cache.get(size)
            if scaled is None:
                source_width = max(1, self.source_pixbuf.get_width())
                source_height = max(1, self.source_pixbuf.get_height())
                factor = min(size / source_width, size / source_height)
                width = max(1, int(round(source_width * factor)))
                height = max(1, int(round(source_height * factor)))
                fitted = self.source_pixbuf.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
                if width == size and height == size:
                    scaled = fitted
                else:
                    canvas = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, size, size)
                    canvas.fill(0x00000000)
                    fitted.copy_area(
                        0, 0, width, height, canvas,
                        (size - width) // 2, (size - height) // 2,
                    )
                    scaled = canvas
                self._scaled_icon_cache[size] = scaled
            self.image.set_from_pixbuf(scaled)
        else:
            self.image.set_pixel_size(size)

    def _enter(self, *_args):
        # Keep the icon's allocation perfectly square on hover. Only its
        # background changes; no per-frame margin/size changes are performed.
        self.hover = True
        self.get_style_context().add_class("dock-item-hover")
        return False

    def _leave(self, *_args):
        self.hover = False
        self.get_style_context().remove_class("dock-item-hover")
        return False

    def pulse_minimize(self):
        """Use a brief highlight instead of a bouncing or jumping icon."""
        if self.app.settings.get("reduced_motion"):
            return
        source = getattr(self, "_minimize_pulse_source", None)
        if source:
            remove_glib_source(source)
        context = self.get_style_context()
        context.add_class("minimize-flash")
        def clear_flash():
            if self.get_parent() is not None:
                context.remove_class("minimize-flash")
            self._minimize_pulse_source = None
            return False
        self._minimize_pulse_source = GLib.timeout_add(230, clear_flash)

    def pulse_launch(self):
        """Show launch feedback on the pinned icon without moving a window."""
        if self.app.settings.get("reduced_motion"):
            return
        if self._launch_pulse_source:
            remove_glib_source(self._launch_pulse_source)
        context = self.get_style_context()
        context.add_class("launch-flash")

        def clear_flash():
            if self.get_parent() is not None:
                context.remove_class("launch-flash")
            self._launch_pulse_source = None
            return False

        self._launch_pulse_source = GLib.timeout_add(260, clear_flash)

    def clear_launch_pulse(self):
        if self._launch_pulse_source:
            remove_glib_source(self._launch_pulse_source)
            self._launch_pulse_source = None
        self.get_style_context().remove_class("launch-flash")

    def _button_press(self, _widget, event):
        if event.button == 3:
            self._context_menu(event)
            return True
        # Left-button dragging is handled by GTK DnD to reorder pinned items.
        return False

    def _clicked(self, *_args):
        if getattr(self, "_veyra_drag_suppress_click", False):
            self._veyra_drag_suppress_click = False
            return False
        self.app.activate_or_launch(self.item)

    def set_active(self, active: bool):
        active = bool(active)
        if self._active_state is active:
            return
        self._active_state = active
        context = self.get_style_context()
        if active:
            context.add_class("active-app")
            self.indicator.show()
        else:
            context.remove_class("active-app")
            self.indicator.hide()

    def _context_menu(self, event=None):
        menu = Gtk.Menu()
        self._menu_item(menu, f"Otwórz {self.item.get('name', 'aplikację')}", lambda: self.app.launch(self.item))
        menu.append(Gtk.SeparatorMenuItem())
        wins = self.app.windows_for(self.item)
        if wins:
            for win in wins[:6]:
                label = ("◉ " if win.is_active() else "") + (win.get_name() or "Okno")[:34]
                self._menu_item(menu, label, lambda w=win: self.app.activate_window(w))
            menu.append(Gtk.SeparatorMenuItem())
            self._menu_item(menu, "Minimalizuj wszystkie", lambda: self.app.minimize_windows(wins))
            self._menu_item(menu, "Przywróć wszystkie", lambda: [self.app.restore_window(w, activate=False) for w in wins])
            self._menu_item(menu, "Maksymalizuj wszystkie", lambda: [w.maximize() for w in wins])
            self._menu_item(menu, "Przywróć poprzedni rozmiar", lambda: [w.unmaximize() for w in wins])
            self._menu_item(menu, "Zamknij wszystkie", lambda: [w.close(Gtk.get_current_event_time()) for w in wins])
            menu.append(Gtk.SeparatorMenuItem())
        self._menu_item(menu, "Przesuń w lewo", lambda: self.app.move_launcher(self.item, -1))
        self._menu_item(menu, "Przesuń w prawo", lambda: self.app.move_launcher(self.item, 1))
        menu.append(Gtk.SeparatorMenuItem())
        self._menu_item(menu, "Usuń z Docka", lambda: self.app.remove_launcher(self.item))
        menu_popup(menu, self, event)

    @staticmethod
    def _menu_item(menu, label, callback):
        item = Gtk.MenuItem(label=label)
        item.connect("activate", lambda *_: callback())
        menu.append(item)


class ControlCenter(Gtk.Popover):
    def __init__(self, relative_to: Gtk.Widget, app: "MacDockApp", position=Gtk.PositionType.TOP):
        super().__init__(relative_to=relative_to)
        self.set_position(position)
        self.app = app
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        outer.get_style_context().add_class("popover-card")
        outer.set_size_request(308, -1)
        outer.set_margin_top(3); outer.set_margin_bottom(3); outer.set_margin_start(4); outer.set_margin_end(4)
        title = Gtk.Label(label="Centrum sterowania", xalign=0)
        title.get_style_context().add_class("popover-title")
        outer.pack_start(title, False, False, 0)
        self._add_slider(outer, "Dźwięk", "sink", "audio-volume-high-symbolic")
        self._add_slider(outer, "Mikrofon", "source", "audio-input-microphone-symbolic")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mute_out = Gtk.Button(label="Wycisz dźwięk"); mute_out.get_style_context().add_class("popover-action")
        mute_out.connect("clicked", lambda *_: self._toggle_mute("sink"))
        mute_in = Gtk.Button(label="Wycisz mikrofon"); mute_in.get_style_context().add_class("popover-action")
        mute_in.connect("clicked", lambda *_: self._toggle_mute("source"))
        row.pack_start(mute_out, True, True, 0); row.pack_start(mute_in, True, True, 0)
        outer.pack_start(row, False, False, 0)
        quick = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        network = Gtk.Button.new_with_label("Sieć")
        network.get_style_context().add_class("popover-action")
        network.connect("clicked", lambda button: self.app.topbar._network_menu(button))
        power = Gtk.Button.new_with_label("Zasilanie")
        power.get_style_context().add_class("popover-action")
        power.connect("clicked", lambda button: self.app.show_power_menu(button))
        quick.pack_start(network, True, True, 0)
        quick.pack_start(power, True, True, 0)
        outer.pack_start(quick, False, False, 0)
        prefs = Gtk.Button(label="Ustawienia dźwięku…"); prefs.get_style_context().add_class("popover-action")
        prefs.connect("clicked", lambda *_: (self.popdown(), self.app.open_sound_settings()))
        outer.pack_start(prefs, False, False, 0)
        self.add(outer)
        self.show_all()

    def _add_slider(self, parent, title, kind, icon):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        label = Gtk.Label(label=title, xalign=0); label.get_style_context().add_class("popover-subtitle")
        value_label = Gtk.Label(label="—", xalign=1); value_label.get_style_context().add_class("popover-subtitle")
        top.pack_start(label, True, True, 0); top.pack_end(value_label, False, False, 0)
        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 150, 1)
        slider.set_draw_value(False); slider.set_hexpand(True); slider.set_size_request(274, 32)
        slider.set_has_origin(False)
        value = self.app.audio_volume(kind)
        slider.set_value(value); value_label.set_text(f"{int(value)}%")
        slider.connect("value-changed", self._slider_changed, kind, value_label)
        box.pack_start(top, False, False, 0); box.pack_start(slider, False, False, 0)
        parent.pack_start(box, False, False, 0)

    def _slider_changed(self, slider, kind, value_label):
        value = int(slider.get_value())
        value_label.set_text(f"{value}%")
        self.app.queue_audio_change(kind, value)

    def _toggle_mute(self, kind):
        target = "@DEFAULT_SINK@" if kind == "sink" else "@DEFAULT_SOURCE@"
        run(["pactl", f"set-{ 'sink' if kind == 'sink' else 'source' }-mute", target, "toggle"])


class TopBar(Gtk.Window):
    """Compact custom macOS-inspired top bar with a live window switcher."""
    def __init__(self, app: "MacDockApp"):
        super().__init__(title="Veyra Shell Top Bar")
        self.app = app
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        # The bar is mouse-interactive but must never become the focused client;
        # this keeps keyboard input and normal desktop/window interactions in XFCE.
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.stick()
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.last_active = None
        self.last_active_index = 0
        self.bar_height = self.app.topbar_height()
        self._build()
        self.set_default_size(app.monitor.width, self.bar_height)
        self.set_size_request(app.monitor.width, self.bar_height)
        self.set_halign(Gtk.Align.FILL)
        self.connect("realize", self._position_initial)
        screen = self.app.wnck_screen
        self._refresh_source = None
        self._refreshing = False
        self._active_process_source = None
        screen.connect("active-window-changed", self._active_changed)
        screen.connect("window-opened", self.schedule_refresh)
        screen.connect("window-closed", self.schedule_refresh)
        screen.connect("active-workspace-changed", self.schedule_refresh)
        self.schedule_refresh()
        # Some X11 clients do not emit a timely window-opened/name-changed
        # notification through libwnck. A light heartbeat guarantees that new
        # windows and workspace moves eventually appear in the task strip.
        poll_seconds = 12 if self.app.settings.get("low_memory_mode", False) else 7
        self._task_poll_source = GLib.timeout_add_seconds(poll_seconds, self.refresh)

    def _build(self):
        shell = Gtk.EventBox()
        shell.set_name("topbar-shell")
        shell.set_visible_window(True)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        row.set_valign(Gtk.Align.CENTER)
        shell.add(row)
        self.control_buttons = []
        self.dividers = []

        # The Ubuntu-style overview is intentionally bound to Super only.
        # The top bar uses a compact Veyra brand button instead of an Activities label.
        self.menu_button = Gtk.Button()
        self.menu_button.set_name("topbar-logo-button")
        self.menu_button.set_relief(Gtk.ReliefStyle.NONE)
        logo = Gtk.Image.new_from_icon_name("veyra-shell", Gtk.IconSize.MENU)
        logo.set_pixel_size(21)
        self.menu_button.add(logo)
        self.menu_button.set_tooltip_text("Veyra · aplikacje i ustawienia")
        self.menu_button.connect("clicked", self._show_app_menu)
        row.pack_start(self.menu_button, False, False, 0)
        self.control_buttons.append(self.menu_button)

        self.active_revealer = Gtk.Revealer()
        self.active_revealer.set_transition_duration(230)
        self.active_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.active_label = Gtk.Label(label="Pulpit", xalign=0)
        self.active_label.set_name("topbar-active")
        self.active_label.set_ellipsize(3)
        self.active_label.set_max_width_chars(20)
        self.active_revealer.add(self.active_label)
        self.active_revealer.set_reveal_child(True)
        row.pack_start(self.active_revealer, False, False, 0)

        divider = Gtk.Box(); divider.set_name("topbar-divider"); divider.set_size_request(1, 22)
        self.dividers.append(divider)
        row.pack_start(divider, False, False, 0)

        self.task_scroll = Gtk.ScrolledWindow()
        self.task_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.task_scroll.set_shadow_type(Gtk.ShadowType.NONE)
        self.task_scroll.set_can_focus(False)
        self.task_scroll.set_hexpand(True)
        self.task_scroll.set_min_content_width(120)
        self.task_scroll.set_size_request(220, max(28, self.bar_height - 4))
        self.task_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.task_row.set_valign(Gtk.Align.CENTER)
        self.task_row.set_halign(Gtk.Align.FILL)
        self.task_row.set_hexpand(True)
        self.task_row.set_vexpand(False)
        self.task_row.get_style_context().add_class("top-task-row")
        self.task_row.set_tooltip_text("Upuść kartę tutaj, aby umieścić ją na końcu listy okien.")
        setup_reorder_drag(
            self.task_row, "task-row", self.handle_task_drag_drop, source_enabled=False,
        )
        self.task_scroll.set_vexpand(False)
        self.task_scroll.add(self.task_row)
        self.task_scroll.add_events(Gdk.EventMask.SCROLL_MASK)
        self.task_scroll.connect("scroll-event", self._scroll_tasks)
        row.pack_start(self.task_scroll, True, True, 0)

        self.workspace_label = Gtk.Label(label="PULPIT 1")
        self.workspace_label.set_name("topbar-active")
        row.pack_start(self.workspace_label, False, False, 2)

        divider2 = Gtk.Box(); divider2.set_name("topbar-divider"); divider2.set_size_request(1, 22)
        self.dividers.append(divider2)
        row.pack_start(divider2, False, False, 2)

        self.weather_button = Gtk.Button()
        self.weather_button.set_name("topbar-weather")
        self.weather_button.set_focus_on_click(False)
        self.weather_button.get_style_context().add_class("topbar-button")
        weather_inline = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.weather_inline_icon = Gtk.Image.new_from_icon_name("weather-clear-symbolic", Gtk.IconSize.MENU)
        self.weather_inline_icon.set_pixel_size(17)
        self.weather_inline_temp = Gtk.Label(label="—°")
        weather_inline.pack_start(self.weather_inline_icon, False, False, 0)
        weather_inline.pack_start(self.weather_inline_temp, False, False, 0)
        self.weather_button.add(weather_inline)
        self.weather_button.set_tooltip_text("Pogoda · lokalizacja przybliżona na podstawie adresu IP")
        self.weather_button.connect("clicked", self._show_weather)
        self.weather_button.connect("button-press-event", self._weather_right_click)
        self.weather_button.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        row.pack_start(self.weather_button, False, False, 0)
        self.control_buttons.append(self.weather_button)

        self.weather_float_window = Gtk.Window(title="Veyra Pogoda")
        self.weather_float_window.set_decorated(False)
        self.weather_float_window.set_resizable(False)
        self.weather_float_window.set_keep_above(True)
        self.weather_float_window.set_skip_taskbar_hint(True)
        self.weather_float_window.set_skip_pager_hint(True)
        self.weather_float_window.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.weather_float_window.set_accept_focus(False)
        self.weather_float_window.set_focus_on_map(False)
        self.weather_float_window.stick()
        self.weather_float_window.set_app_paintable(True)
        float_visual = self.weather_float_window.get_screen().get_rgba_visual()
        if float_visual:
            self.weather_float_window.set_visual(float_visual)
        float_shell = Gtk.EventBox()
        float_shell.set_name("weather-float-shell")
        float_shell.set_visible_window(True)
        self.weather_float_button = Gtk.Button()
        self.weather_float_button.set_relief(Gtk.ReliefStyle.NONE)
        self.weather_float_button.get_style_context().add_class("weather-float-button")
        self.weather_float_button.set_focus_on_click(False)
        float_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        self.weather_float_icon = Gtk.Image.new_from_icon_name("weather-clear-symbolic", Gtk.IconSize.DIALOG)
        self.weather_float_icon.set_pixel_size(26)
        self.weather_float_temp = Gtk.Label(label="—°")
        self.weather_float_temp.get_style_context().add_class("weather-float-temp")
        float_row.pack_start(self.weather_float_icon, False, False, 0)
        float_row.pack_start(self.weather_float_temp, False, False, 0)
        self.weather_float_button.add(float_row)
        self.weather_float_button.set_tooltip_text("Kliknij lub kliknij prawym przyciskiem, aby ustawić pogodę")
        self.weather_float_button.connect("clicked", self._show_weather)
        self.weather_float_button.connect("button-press-event", self._weather_right_click)
        self.weather_float_button.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        float_shell.add(self.weather_float_button)
        self.weather_float_window.add(float_shell)
        self.weather_float_window.set_default_size(132, 42)
        self.weather_float_window.connect("realize", lambda *_: self._position_weather_float())
        self.weather_float_window.hide()
        self.weather_button.set_no_show_all(True)
        self.weather_button.hide()
        self.connect("hide", lambda *_: self.weather_float_window.hide())
        self.connect("show", lambda *_: GLib.idle_add(self._apply_weather_mode))

        self.update_button = Gtk.Button()
        self.update_button.get_style_context().add_class("topbar-button")
        self.update_button.set_tooltip_text("Veyra Update Center · sprawdź wydania GitHub")
        self.update_button.set_focus_on_click(False)
        update_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.update_icon = Gtk.Image.new_from_icon_name("software-update-available-symbolic", Gtk.IconSize.MENU)
        self.update_label = Gtk.Label(label="Aktualizuj")
        self.update_label.set_no_show_all(True)
        update_content.pack_start(self.update_icon, False, False, 0)
        update_content.pack_start(self.update_label, False, False, 0)
        self.update_button.add(update_content)
        self.update_button.connect("clicked", self.app.show_update_center)
        row.pack_start(self.update_button, False, False, 0)
        self.control_buttons.append(self.update_button)

        self.control_button = Gtk.Button.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.MENU)
        self.control_button.get_style_context().add_class("topbar-button")
        self.control_button.set_tooltip_text("Centrum sterowania · sieć, dźwięk i zasilanie")
        self.control_button.set_focus_on_click(False)
        self.control_button.connect("clicked", self._open_control_center)
        row.pack_start(self.control_button, False, False, 0)
        self.control_buttons.append(self.control_button)

        self.clock = Gtk.Label()
        self.clock.set_name("topbar-clock")
        row.pack_start(self.clock, False, False, 0)
        self.add(shell)
        self._tick_clock()
        self.clock_source = GLib.timeout_add_seconds(1, self._tick_clock)

    def _position_initial(self, *_args):
        self.app.refresh_monitor()
        self.bar_height = self.app.topbar_height()
        self.set_size_request(self.app.monitor.width, self.bar_height)
        self.resize(self.app.monitor.width, self.bar_height)
        self.move(self.app.monitor.x, self.app.monitor.y)
        # Reserve a slim top work area after the WM has mapped the dock window.
        GLib.timeout_add(260, self._apply_strut)
        self._apply_weather_mode()

    def _position_weather_float(self):
        if not hasattr(self, "weather_float_window") or not self.weather_float_window.get_visible():
            return False
        self.app.refresh_monitor()
        width, height = 132, 42
        x = self.app.monitor.x + max(0, self.app.monitor.width - width - 18)
        y = self.app.monitor.y + max(10, self.bar_height - 7)
        self.weather_float_window.resize(width, height)
        self.weather_float_window.move(x, y)
        return False

    def _apply_weather_mode(self):
        """Keep weather inside the top bar; never create a detached HUD card."""
        if not hasattr(self, "weather_button"):
            return False
        enabled = bool(self.app.settings.get("weather_enabled", True))
        # Migrate stale settings from 0.12.3 and ignore the old floating mode.
        if self.app.settings.get("weather_display_mode") != "inline":
            self.app.settings["weather_display_mode"] = "inline"
            save_json(SETTINGS_FILE, self.app.settings)
        inline = enabled
        self.weather_button.set_no_show_all(not inline)
        self.weather_button.set_visible(inline)
        weather_float = getattr(self, "weather_float_window", None)
        if weather_float is not None:
            weather_float.hide()
        return False

    def set_weather_display(self, icon_key, temperature, tooltip="Pogoda"):
        asset = DATA_DIR / "assets" / "weather" / f"{icon_key}.svg"
        if asset.is_file():
            try:
                inline_pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(asset), 18, 18, True)
                float_pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(asset), 28, 28, True)
                self.weather_inline_icon.set_from_pixbuf(inline_pixbuf)
                self.weather_float_icon.set_from_pixbuf(float_pixbuf)
            except Exception:
                pass
        self.weather_inline_temp.set_text(str(temperature))
        self.weather_float_temp.set_text(str(temperature))
        self.weather_button.set_tooltip_text(tooltip)
        self.weather_float_button.set_tooltip_text(tooltip + " · kliknij prawym przyciskiem, aby zmienić sposób wyświetlania")

    def _weather_right_click(self, _widget, event):
        if getattr(event, "button", 0) == 3:
            self._show_weather(_widget)
            return True
        return False

    def _remove_strut(self):
        """Remove EWMH work-area reservations before a fullscreen game takes over."""
        run(["xprop", "-name", "Veyra Shell Top Bar", "-remove", "_NET_WM_STRUT"])
        run(["xprop", "-name", "Veyra Shell Top Bar", "-remove", "_NET_WM_STRUT_PARTIAL"])

    def _apply_strut(self):
        if getattr(self.app, "_fullscreen_suppressed", False):
            self._remove_strut()
            return False
        width = max(1, self.app.monitor.width)
        height = int(self.app.topbar_height())
        launch_detached(["xprop", "-name", "Veyra Shell Top Bar", "-f", "_NET_WM_STRUT", "32c", "-set", "_NET_WM_STRUT", f"0, 0, {height}, 0"])
        launch_detached(["xprop", "-name", "Veyra Shell Top Bar", "-f", "_NET_WM_STRUT_PARTIAL", "32c", "-set", "_NET_WM_STRUT_PARTIAL", f"0, 0, {height}, 0, 0, 0, 0, 0, 0, {width-1}, 0, 0"])
        return False

    def apply_scale(self):
        self.app.refresh_monitor()
        self.bar_height = self.app.topbar_height()
        self.set_size_request(self.app.monitor.width, self.bar_height)
        self.resize(self.app.monitor.width, self.bar_height)
        self.move(self.app.monitor.x, self.app.monitor.y)
        factor = self.app.topbar_scale_factor()
        button_height = max(21, round(31 * factor))
        for button in getattr(self, "control_buttons", []):
            button.set_size_request(-1, button_height)
        divider_height = max(18, round(25 * factor))
        for divider in getattr(self, "dividers", []):
            divider.set_size_request(1, divider_height)
        self.task_scroll.set_size_request(max(100, int(self.app.monitor.width * .20)), max(24, self.bar_height - 4))
        for button in getattr(self, "task_buttons", []):
            button.set_size_request(max(76, round(102 * factor)), max(21, round(31 * factor)))
        GLib.timeout_add(120, self._apply_strut)
        self._position_weather_float()
        self.refresh()

    def _tick_clock(self):
        self.clock.set_text(time.strftime("%a  %d %b   %H:%M"))
        return True

    def _current_windows(self):
        """Return every user-facing app window, including windows on other desktops.

        The old task list filtered both SKIP_TASKLIST windows and every window
        outside the active workspace. On some XFCE setups that combination hid
        all application cards (for example, when the user was on an empty
        workspace, or an app set _NET_WM_STATE_SKIP_TASKBAR). The top bar is
        already excluded by its DOCK window type, so the task list can safely
        use the user-facing NORMAL/DIALOG/UTILITY types as its source of truth.
        """
        wins = []
        seen = set()
        for win in (self.app.wnck_screen.get_windows() or []):
            try:
                if win.get_window_type() not in (
                    Wnck.WindowType.NORMAL,
                    Wnck.WindowType.DIALOG,
                    Wnck.WindowType.UTILITY,
                ):
                    continue
                title = str(win.get_name() or "").strip()
                if title in {
                    "Veyra Shell Top Bar",
                    "Veyra Shell Dock",
                    "Veyra Shell Launcher",
                    "Veyra Shell Overview",
                }:
                    continue
                xid = int(win.get_xid())
                if xid in seen:
                    continue
                seen.add(xid)
                wins.append(win)
            except Exception:
                continue
        return wins

    @staticmethod
    def _task_workspace_number(win):
        """Return a 1-based workspace number, or None for sticky/unknown windows."""
        try:
            if win.is_sticky():
                return None
            workspace = win.get_workspace()
            if workspace is None:
                return None
            return int(workspace.get_number()) + 1
        except Exception:
            return None

    def schedule_refresh(self, *_args):
        if self._refresh_source is None:
            self._refresh_source = GLib.timeout_add(90, self._scheduled_refresh)
        return False

    def _scheduled_refresh(self):
        self._refresh_source = None
        self.refresh()
        return False

    def refresh(self, *_args):
        # Do not call Wnck.Screen.force_update() from a Wnck signal callback.
        # It re-enters libwnck's client-list update and triggers reentrancy_guard warnings.
        if self._refreshing:
            return False
        self._refreshing = True
        try:
            self._refresh_impl()
        finally:
            self._refreshing = False
        return False

    def _refresh_impl(self):
        wins = self._current_windows()
        stored_order = [str(x) for x in self.app.settings.get("topbar_order", [])]
        if stored_order:
            rank = {key: index for index, key in enumerate(stored_order)}
            original = {self._task_key(win): index for index, win in enumerate(wins)}
            wins.sort(key=lambda win: (rank.get(self._task_key(win), len(rank) + original.get(self._task_key(win), 0))))
        ids = []
        for win in wins:
            try:
                ids.append((
                    int(win.get_xid()),
                    str(win.get_name() or ""),
                    self._task_workspace_number(win),
                ))
            except Exception:
                ids.append((id(win), str(win.get_name() or ""), None))
        if ids != getattr(self, "task_window_ids", None):
            for child in self.task_row.get_children():
                self.task_row.remove(child)
            active = self.app.wnck_screen.get_active_window()
            active_workspace = self.app.wnck_screen.get_active_workspace()
            try:
                active_workspace_number = int(active_workspace.get_number()) + 1 if active_workspace is not None else None
            except Exception:
                active_workspace_number = None
            task_buttons = []
            if not wins:
                empty = Gtk.Label(label="Brak otwartych okien")
                empty.set_name("topbar-empty-tasks")
                empty.set_xalign(0.0)
                empty.set_tooltip_text("Otwórz aplikację, a jej karta pojawi się tutaj.")
                self.task_row.pack_start(empty, False, False, 8)
            for win in wins:
                button = Gtk.Button()
                button.set_relief(Gtk.ReliefStyle.NONE)
                button.set_can_focus(True)
                button.set_focus_on_click(False)
                button.set_can_default(True)
                button.set_hexpand(False)
                button.set_vexpand(False)
                button.set_tooltip_text("Kliknij, aby przełączyć okno; PPM — menu okna")
                button.get_style_context().add_class("top-task")
                card_height = max(21, round(31 * self.app.topbar_scale_factor()))
                card_width = max(76, round(102 * self.app.topbar_scale_factor()))
                button.set_size_request(card_width, card_height)
                button.set_hexpand(False)
                button.set_vexpand(False)
                button.set_can_focus(True)
                button.set_focus_on_click(False)
                button.set_tooltip_text("Kliknij, aby przełączyć okno; PPM — menu okna")
                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
                try:
                    pix = win.get_mini_icon() or win.get_icon()
                    if pix:
                        icon_widget = Gtk.Image.new_from_pixbuf(pix.scale_simple(16, 16, GdkPixbuf.InterpType.BILINEAR))
                        button._veyra_icon_pixbuf = pix
                        button._veyra_icon_widget = icon_widget
                        box.pack_start(icon_widget, False, False, 0)
                except Exception:
                    pass
                title = str(win.get_name() or "Okno")
                workspace_number = self._task_workspace_number(win)
                if workspace_number is not None and workspace_number != active_workspace_number:
                    workspace_badge = Gtk.Label(label=f"P{workspace_number}")
                    workspace_badge.get_style_context().add_class("top-task-workspace-badge")
                    box.pack_start(workspace_badge, False, False, 0)
                    button.get_style_context().add_class("other-workspace")
                label = Gtk.Label(label=title[:22])
                label.set_ellipsize(3)
                label.set_max_width_chars(17)
                label.set_halign(Gtk.Align.START)
                box.pack_start(label, False, False, 0)
                button.add(box)
                if workspace_number is None:
                    workspace_hint = "wszystkie pulpity" if getattr(win, "is_sticky", lambda: False)() else "pulpit nieznany"
                else:
                    workspace_hint = f"pulpit {workspace_number}"
                button.set_tooltip_text(
                    f"{title} · {workspace_hint} · kliknij, aby przełączyć; przeciągnij na kartę innego okna lub numer pulpitu"
                )
                button.connect("clicked", self._activate_window, int(win.get_xid()))
                button.connect("button-press-event", self._task_context_menu, int(win.get_xid()))
                setup_reorder_drag(
                    button,
                    self._task_key(win),
                    self.handle_task_drag_drop,
                )
                button.connect("enter-notify-event", self._task_hover, True)
                button.connect("leave-notify-event", self._task_hover, False)
                # GTK's native DnD threshold preserves normal click activation while
                # reliably starting a drag after a real pointer movement.
                task_wrap = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=1)
                task_wrap.get_style_context().add_class("top-task-wrap")
                task_wrap.pack_start(button, True, True, 0)
                overflow = Gtk.MenuButton(label="⋯")
                overflow.set_relief(Gtk.ReliefStyle.NONE)
                overflow.get_style_context().add_class("task-menu")
                overflow.set_focus_on_click(False)
                overflow.set_tooltip_text("Opcje tego okna")
                overflow.set_popup(self._build_task_menu(int(win.get_xid())))
                task_wrap.pack_start(overflow, False, False, 0)
                self.task_row.pack_start(task_wrap, False, False, 0)
                task_buttons.append(button)
            self.task_row.show_all()
            self.task_window_ids = ids
            self.task_buttons = task_buttons
            self.task_windows = wins
        active = self.app.wnck_screen.get_active_window()
        for button, win in zip(getattr(self, "task_buttons", []), getattr(self, "task_windows", [])):
            context = button.get_style_context()
            if win == active:
                context.add_class("active")
            else:
                context.remove_class("active")
        index = self.app._workspace_index()
        self.workspace_label.set_text(f"PULPIT {index + 1}")
        active_name = "Pulpit"
        if active:
            app_name = active.get_application().get_name() if active.get_application() else ""
            active_name = app_name or active.get_name() or "Aplikacja"
        if self.active_label.get_text() != active_name:
            self.active_label.set_text(active_name[:22])
        return False

    @staticmethod
    def _task_key(win):
        try:
            return f"task:{int(win.get_xid())}"
        except Exception:
            return f"task:{id(win)}"

    def handle_task_drag_drop(self, source, destination, after=False):
        """Reorder a top-bar task card or move its window onto a workspace chip."""
        if not source.startswith("task:"):
            return False
        if destination.startswith("task:"):
            return self._reorder_task_drop(source, destination, after=after)
        if destination == "task-row":
            return self._reorder_task_drop(source, None, after=False)
        if destination.startswith("workspace:"):
            try:
                target_index = int(destination.split(":", 1)[1])
            except (TypeError, ValueError):
                return False
            spaces = self.app.wnck_screen.get_workspaces() or []
            if not 0 <= target_index < len(spaces):
                return False
            win = self._find_live_window(source.split(":", 1)[1])
            if win is None:
                self.schedule_refresh()
                return False
            target_workspace = spaces[target_index]
            try:
                if win.get_workspace() == target_workspace and not win.is_sticky():
                    target_workspace.activate(wnck_timestamp())
                    return True
                if win.is_sticky():
                    win.unstick()
                win.move_to_workspace(target_workspace)
                target_workspace.activate(wnck_timestamp())
                self.schedule_refresh()
                self.app.dock.workspace_switcher.schedule_refresh()
                self.app.notify(f"Przeniesiono okno „{(win.get_name() or 'Okno')[:48]}” na pulpit {target_index + 1}.")
                return True
            except Exception as exc:
                self.app.notify(f"Nie udało się przenieść okna na wybrany pulpit: {exc}")
                self.schedule_refresh()
                return False
        return False

    def _reorder_task_drop(self, source, destination, after=False):
        """Persist drag order based on the cards exactly as they are currently displayed."""
        if not source.startswith("task:"):
            return False
        live_keys = [self._task_key(win) for win in self._current_windows()]
        live_set = set(live_keys)
        displayed_keys = [
            self._task_key(win) for win in getattr(self, "task_windows", [])
            if self._task_key(win) in live_set
        ]
        # Include windows that appeared between the last render and the drop.
        displayed_set = set(displayed_keys)
        displayed_keys.extend(key for key in live_keys if key not in displayed_set)
        if destination is not None and not str(destination).startswith("task:"):
            return False
        reordered = reorder_task_keys(displayed_keys, source, destination, after=after)
        if reordered is None:
            return False
        # XIDs of closed windows are discarded; live windows always keep their visible order.
        self.app.settings["topbar_order"] = reordered[-96:]
        save_json(SETTINGS_FILE, self.app.settings)
        self.task_window_ids = None
        self.refresh()
        return True

    def _scroll_tasks(self, _widget, event):
        adj = self.task_scroll.get_hadjustment()
        step = 80
        if event.direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.RIGHT):
            adj.set_value(adj.get_value() + step)
        elif event.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.LEFT):
            adj.set_value(adj.get_value() - step)
        elif event.direction == Gdk.ScrollDirection.SMOOTH:
            deltas = event.get_scroll_deltas()
            if len(deltas) == 3:  # PyGObject exposes the success flag as the first return value.
                _success, dx, dy = deltas
            else:
                dx, dy = deltas
            delta = dx if abs(dx) > abs(dy) else dy
            adj.set_value(adj.get_value() + delta * step)
        return True

    def _task_hover(self, button, _event, entering):
        """Use a stable highlight; resizing hover targets caused missed clicks."""
        context = button.get_style_context()
        if entering:
            context.add_class("top-task-hover")
        else:
            context.remove_class("top-task-hover")
        return False

    def _find_live_window(self, xid):
        """Resolve an XID at click time so stale cards never target a closed Wnck window."""
        try:
            target_xid = int(xid.get_xid()) if hasattr(xid, "get_xid") else int(xid)
            for candidate in self.app.wnck_screen.get_windows() or []:
                if int(candidate.get_xid()) == target_xid:
                    return candidate
        except Exception:
            pass
        return None

    def _activate_window(self, _button, xid):
        if getattr(_button, "_veyra_drag_suppress_click", False):
            _button._veyra_drag_suppress_click = False
            return False
        win = self._find_live_window(xid)
        if win is not None:
            self.app.activate_window(win)
        else:
            self.refresh()

    def _active_changed(self, _screen, _previous):
        # libwnck can emit this while its own client-list update is in progress.
        # Defer every list/window query until the signal stack has unwound.
        if self._active_process_source is None:
            self._active_process_source = GLib.idle_add(self._process_active_changed)
        self.schedule_refresh()
        return False

    def _process_active_changed(self):
        self._active_process_source = None
        active = self.app.wnck_screen.get_active_window()
        windows = self._current_windows()
        try:
            new_index = windows.index(active)
        except ValueError:
            new_index = self.last_active_index
        direction = new_index >= self.last_active_index
        self.last_active_index = new_index
        if not self.app.settings.get("reduced_motion"):
            self.active_revealer.set_transition_type(
                Gtk.RevealerTransitionType.SLIDE_LEFT if direction else Gtk.RevealerTransitionType.SLIDE_RIGHT
            )
            self.active_revealer.set_reveal_child(False)
            GLib.timeout_add(45, lambda: self.active_revealer.set_reveal_child(True) or False)
        return False

    def _build_task_menu(self, xid):
        menu = Gtk.Menu()
        def with_window(action):
            def invoke(*_args):
                win = self._find_live_window(xid)
                if win is None:
                    self.refresh()
                    return
                if action == "activate":
                    self.app.activate_window(win)
                elif action == "restore":
                    self.app.restore_window(win, activate=True)
                elif action == "minimize":
                    self.app.minimize_window(win)
                elif action == "maximize":
                    win.maximize()
                elif action == "unmaximize":
                    win.unmaximize()
                elif action == "close":
                    win.close(Gtk.get_current_event_time())
                elif action == "pin":
                    self.app.pin_window(win)
            return invoke
        self._menu_item(menu, "Uaktywnij okno", with_window("activate"))
        self._menu_item(menu, "Przywróć", with_window("restore"))
        self._menu_item(menu, "Minimalizuj", with_window("minimize"))
        self._menu_item(menu, "Maksymalizuj", with_window("maximize"))
        self._menu_item(menu, "Przywróć rozmiar", with_window("unmaximize"))
        menu.append(Gtk.SeparatorMenuItem())
        self._menu_item(menu, "Przypnij do Docka", with_window("pin"))
        self._menu_item(menu, "Zamknij okno", with_window("close"))
        menu.show_all()
        return menu

    def _task_context_menu(self, _button, event, xid):
        if event.button != 3:
            return False
        win = self._find_live_window(xid)
        if win is None:
            self.refresh()
            return True
        menu = Gtk.Menu()
        self._menu_item(menu, "Uaktywnij okno", lambda: self._activate_window(None, win))
        if win.is_minimized():
            self._menu_item(menu, "Przywróć", lambda: self.app.restore_window(win, activate=True))
        else:
            self._menu_item(menu, "Minimalizuj", lambda: self.app.minimize_window(win))
        if win.is_maximized():
            self._menu_item(menu, "Przywróć rozmiar", lambda: win.unmaximize())
        else:
            self._menu_item(menu, "Maksymalizuj", lambda: win.maximize())
        menu.append(Gtk.SeparatorMenuItem())
        self._menu_item(menu, "Zamknij okno", lambda: win.close(Gtk.get_current_event_time()))
        menu.append(Gtk.SeparatorMenuItem())
        self._menu_item(menu, "Przypnij aplikację do Docka", lambda: self.app.pin_window(win))
        menu_popup(menu, _button, event)
        return True

    @staticmethod
    def _menu_item(menu, label, callback):
        item = Gtk.MenuItem(label=label)
        item.connect("activate", lambda *_: callback())
        menu.append(item)

    def _show_app_menu(self, widget):
        self.app.show_launcher()


    def _show_weather(self, widget):
        menu = Gtk.Menu()
        location = self.app.settings.get("weather_location") or "Lokalizacja nieustalona"
        text = self.app.settings.get("weather_text") or "Brak danych pogodowych"
        header = Gtk.MenuItem(label=f"{text} · {location}")
        header.set_sensitive(False)
        menu.append(header)
        updated = int(self.app.settings.get("weather_updated", 0) or 0)
        updated_text = time.strftime("Aktualizacja: %H:%M", time.localtime(updated)) if updated else "Brak aktualizacji"
        status = Gtk.MenuItem(label=updated_text)
        status.set_sensitive(False)
        menu.append(status)
        error = str(self.app.settings.get("weather_error", "") or "")
        if error:
            error_item = Gtk.MenuItem(label=f"Problem: {error[:72]}")
            error_item.set_sensitive(False)
            menu.append(error_item)
        menu.append(Gtk.SeparatorMenuItem())
        inline = Gtk.MenuItem(label="Pogoda w górnym pasku ✓")
        inline.connect("activate", lambda *_: self._set_weather_mode("inline"))
        menu.append(inline)
        hide = Gtk.MenuItem(label="Ukryj pogodę")
        hide.connect("activate", lambda *_: self._set_weather_mode("hidden"))
        menu.append(hide)
        refresh = Gtk.MenuItem(label="Odśwież pogodę teraz")
        refresh.connect("activate", lambda *_: self.app.refresh_weather(force=True))
        menu.append(refresh)
        prefs = Gtk.MenuItem(label="Ustawienia pogody…")
        prefs.connect("activate", lambda *_: self.app.open_preferences())
        menu.append(prefs)
        menu_popup(menu, widget)

    def _set_weather_mode(self, mode):
        if mode == "hidden":
            self.app.settings["weather_enabled"] = False
        else:
            self.app.settings["weather_enabled"] = True
            self.app.settings["weather_display_mode"] = "inline"
        save_json(SETTINGS_FILE, self.app.settings)
        self._apply_weather_mode()
        self.app._sync_weather_timer()

    def _network_menu(self, widget):
        self.app.dock._network_menu(widget)

    def _open_control_center(self, widget):
        old = getattr(self.app.dock, "_control_popover", None)
        if old is not None:
            old.popdown()
            old.destroy()
        self.app.dock._control_popover = ControlCenter(widget, self.app, Gtk.PositionType.BOTTOM)
        self.app.dock._control_popover.connect("closed", lambda *_: self.app.dock._schedule_hide())
        self.app.dock._control_popover.popup()


class MacDockWindow(Gtk.Window):
    def __init__(self, app: "MacDockApp"):
        super().__init__(title="Veyra Shell Dock")
        self.app = app
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_accept_focus(False)
        self.stick()
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.hide_timer: int | None = None
        self.is_shown = False
        self.animating = False
        self._animation_source = None
        self.current_y = 0
        self.anim_from = 0
        self.anim_to = 0
        self.anim_started = 0.0
        self.drag_last = 0.0
        self._build()
        max_width = min(760, int(app.monitor.width * min(.78, float(app.settings.get("dock_width_ratio", .70)))))
        self.dock_width = max_width
        self.dock_height = self.app.dock_height()
        self.set_default_size(max_width, self.dock_height)
        self.set_size_request(max_width, self.dock_height)
        self.connect("realize", self._position_initial)
        self.connect("enter-notify-event", self._pointer_enter)
        self.connect("leave-notify-event", self._pointer_leave)
        self.connect("button-press-event", self._background_press)
        self.connect("scroll-event", self._scroll_event)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        self._marker_refresh_source = None
        self._marker_signature = None
        self.app.wnck_screen.connect("active-window-changed", self.schedule_active_marker_refresh)
        self.app.wnck_screen.connect("window-opened", self.schedule_active_marker_refresh)
        self.app.wnck_screen.connect("window-closed", self.schedule_active_marker_refresh)
        self.update_active_markers()

    def _build(self):
        shell = Gtk.EventBox(); shell.set_name("dock-shell"); shell.set_visible_window(True)
        shell.connect("enter-notify-event", self._pointer_enter)
        shell.connect("leave-notify-event", self._pointer_leave)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        row.set_valign(Gtk.Align.CENTER)
        # 0.12.9: lower the complete content row by reducing the inner bottom
        # inset. The dock window itself remains bottom-anchored; workspace
        # controls now sit closer to the screen edge without a gap below the dock.
        row.set_margin_bottom(4)
        shell.add(row)
        self.utility_buttons = []
        self.dividers = []
        self.workspace_switcher = WorkspaceSwitcher(self.app)
        row.pack_start(self.workspace_switcher, False, False, 2)
        divider = Gtk.Box(); divider.set_name("dock-divider"); divider.set_size_request(1, 20)
        self.dividers.append(divider)
        row.pack_start(divider, False, False, 3)
        self.icon_scroll = Gtk.ScrolledWindow()
        self.icon_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.icon_scroll.set_shadow_type(Gtk.ShadowType.NONE)
        self.icon_scroll.add_events(Gdk.EventMask.SCROLL_MASK)
        self.icon_scroll.connect("scroll-event", self._scroll_event)
        self.icon_scroll.set_hexpand(True)
        self.icon_scroll.set_min_content_width(170)
        self.icon_scroll.set_max_content_height(72)
        self.icon_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.icon_scroll.add(self.icon_row)
        row.pack_start(self.icon_scroll, True, True, 0)
        self.icons: list[DockIcon] = []
        for item in self.app.launchers:
            self._append_icon(item)
        divider2 = Gtk.Box(); divider2.set_name("dock-divider"); divider2.set_size_request(1, 20)
        self.dividers.append(divider2)
        row.pack_start(divider2, False, False, 3)
        search = Gtk.Button.new_from_icon_name("system-search-symbolic", Gtk.IconSize.MENU); search.get_style_context().add_class("utility-button")
        search.set_tooltip_text("Biblioteka aplikacji · Aplikacje"); search.connect("clicked", lambda *_: self.app.show_launcher())
        row.pack_start(search, False, False, 0)
        self.utility_buttons.append(search)
        control = Gtk.MenuButton(label="⋯")
        control.set_relief(Gtk.ReliefStyle.NONE)
        control.get_style_context().add_class("utility-button")
        control.set_tooltip_text("Więcej opcji · Ustawienia i narzędzia Veyra")
        self.control_button = control
        overflow_menu = Gtk.Menu()
        self._add_menu_item(overflow_menu, "Centrum sterowania…", lambda: self._open_control_center(self.control_button))
        self._add_menu_item(overflow_menu, "Ustawienia Veyra…", lambda: self.app.open_preferences())
        self._add_menu_item(overflow_menu, "Update Center…", lambda: self.app.show_update_center())
        self._add_menu_item(overflow_menu, "Adresy IP i diagnostyka…", self.app.show_network_info)
        overflow_menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(overflow_menu, "Zamknij Veyra i przywróć XFCE", self.app.quit_and_restore_panels)
        overflow_menu.show_all()
        control.set_popup(overflow_menu)
        row.pack_start(control, False, False, 0)
        self.utility_buttons.append(control)
        # A compact but fully usable MPRIS controller: title, seek bar, position,
        # previous/play-pause/next. The shell is an EventBox so right-click menus
        # do not steal the controls' normal button handling.
        self.music_button = Gtk.EventBox()
        self.music_button.set_name("music-widget-shell")
        self.music_button.set_visible_window(True)
        self.music_button.set_tooltip_text("Sterowanie odtwarzaczem MPRIS · prawy klik: głośność, shuffle i repeat")
        self.music_button.connect("button-press-event", self._music_context)
        self.music_button.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        music_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.music_icon = Gtk.Image.new_from_icon_name("audio-x-generic-symbolic", Gtk.IconSize.MENU)
        self.music_icon.set_pixel_size(15)
        music_row.pack_start(self.music_icon, False, False, 0)

        music_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.music_label = Gtk.Label(label="Brak muzyki", xalign=0)
        self.music_label.set_ellipsize(3)
        self.music_label.set_max_width_chars(22)
        self.music_label.get_style_context().add_class("music-widget-label")
        music_info.pack_start(self.music_label, False, False, 0)
        progress_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.music_progress = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 1)
        self.music_progress.set_draw_value(False)
        self.music_progress.set_hexpand(True)
        self.music_progress.set_size_request(92, 12)
        self.music_progress.get_style_context().add_class("music-progress")
        self.music_progress.set_sensitive(False)
        self.music_progress.connect("value-changed", self._music_seek_changed)
        self.music_progress.connect("button-release-event", self._music_seek_commit)
        self.music_progress.connect("key-release-event", self._music_seek_commit)
        self.music_time = Gtk.Label(label="0:00 / 0:00")
        self.music_time.get_style_context().add_class("music-widget-time")
        progress_row.pack_start(self.music_progress, True, True, 0)
        progress_row.pack_start(self.music_time, False, False, 0)
        music_info.pack_start(progress_row, False, False, 0)
        music_row.pack_start(music_info, True, True, 0)

        self.music_prev = Gtk.Button.new_from_icon_name("media-skip-backward-symbolic", Gtk.IconSize.MENU)
        self.music_play = Gtk.Button.new_from_icon_name("media-playback-start-symbolic", Gtk.IconSize.MENU)
        self.music_next = Gtk.Button.new_from_icon_name("media-skip-forward-symbolic", Gtk.IconSize.MENU)
        for control_button in (self.music_prev, self.music_play, self.music_next):
            control_button.set_relief(Gtk.ReliefStyle.NONE)
            control_button.set_focus_on_click(False)
            control_button.get_style_context().add_class("music-control")
            control_button.set_size_request(21, 21)
        self.music_prev.set_tooltip_text("Poprzedni utwór")
        self.music_play.set_tooltip_text("Odtwórz / wstrzymaj")
        self.music_next.set_tooltip_text("Następny utwór")
        self.music_prev.connect("clicked", lambda *_: self._player_action("previous"))
        self.music_play.connect("clicked", lambda *_: self._player_action("play-pause"))
        self.music_next.connect("clicked", lambda *_: self._player_action("next"))
        music_row.pack_start(self.music_prev, False, False, 0)
        music_row.pack_start(self.music_play, False, False, 0)
        music_row.pack_start(self.music_next, False, False, 0)
        self.music_button.add(music_row)
        self.music_button.set_no_show_all(not bool(self.app.settings.get("music_widget_enabled", True)))
        row.pack_start(self.music_button, False, False, 2)
        self._music_fetching = False
        self._music_updating = False
        self._music_seek_pending = False
        self._music_position_seconds = 0.0
        self._music_position_clock = time.monotonic()
        self._music_progress_source = GLib.timeout_add_seconds(1, self._update_music_progress)
        self.music_state = None
        self.clock = Gtk.Label(); self.clock.set_name("dock-clock")
        self.clock.set_no_show_all(not bool(self.app.settings.get("show_clock", True)))
        row.pack_start(self.clock, False, False, 0)
        shell.connect("button-press-event", self._background_press)
        shell.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.add(shell)
        self._tick_clock()
        self.clock_source = GLib.timeout_add_seconds(1, self._tick_clock)
        self._music_source = GLib.timeout_add_seconds(max(5, int(self.app.settings.get("music_refresh_seconds", 8))), self._tick_music)
        GLib.idle_add(self._tick_music)

    def _apply_music_visibility(self):
        visible = bool(self.app.settings.get("music_widget_enabled", True))
        self.music_button.set_no_show_all(not visible)
        self.music_button.set_visible(visible)
        return False

    def _tick_music(self):
        if not self.app.settings.get("music_widget_enabled", True):
            return True
        # Do not spawn playerctl subprocesses while a fullscreen game is active.
        if getattr(self.app, "_fullscreen_suppressed", False):
            return True
        if self._music_fetching or getattr(self.app, "_shutdown_started", False):
            return True
        self._music_fetching = True

        def worker():
            state = None
            error = ""
            if shutil.which("playerctl"):
                try:
                    result = subprocess.run(
                        ["playerctl", "-a", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}\t{{playerName}}\t{{mpris:length}}"],
                        capture_output=True, text=True, timeout=1.8, check=False,
                    )
                    if result.returncode == 0:
                        state = parse_playerctl_output(result.stdout)
                        if state and state.get("player"):
                            position = subprocess.run(
                                ["playerctl", "--player", str(state["player"]), "position"],
                                capture_output=True, text=True, timeout=1.0, check=False,
                            )
                            try:
                                state["position_seconds"] = max(0.0, float(position.stdout.strip())) if position.returncode == 0 else 0.0
                            except (TypeError, ValueError):
                                state["position_seconds"] = 0.0
                    elif result.stderr.strip():
                        error = result.stderr.strip()[:120]
                except (OSError, subprocess.TimeoutExpired) as exc:
                    error = str(exc)[:120]
            else:
                error = "Brak playerctl"
            GLib.idle_add(self._apply_music_state, state, error)
        threading.Thread(target=worker, daemon=True, name="VeyraMPRIS").start()
        return True

    def _apply_music_state(self, state, error=""):
        self._music_fetching = False
        if getattr(self.app, "_shutdown_started", False):
            return False
        self.music_state = state
        self._music_updating = True
        try:
            if state:
                title = str(state.get("title") or "Nieznany utwór")
                artist = str(state.get("artist") or "")
                player = str(state.get("player") or "Odtwarzacz")
                status = str(state.get("status") or "unknown")
                duration = max(0.0, float(state.get("duration_seconds") or 0.0))
                position = max(0.0, float(state.get("position_seconds") or 0.0))
                if duration > 0:
                    position = min(position, duration)
                self._music_position_seconds = position
                self._music_position_clock = time.monotonic()
                self._music_duration_seconds = duration
                self._music_is_playing = status == "playing"
                self.music_label.set_text(compact_track_label(state, 30))
                self.music_progress.set_range(0.0, max(1.0, duration))
                self.music_progress.set_value(position)
                self.music_progress.set_sensitive(duration > 0)
                self.music_time.set_text(f"{format_media_time(position)} / {format_media_time(duration)}")
                icon_name = "media-playback-pause-symbolic" if self._music_is_playing else "media-playback-start-symbolic"
                self.music_play.set_image(Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU))
                self.music_play.set_tooltip_text("Wstrzymaj" if self._music_is_playing else "Odtwórz")
                for button in (self.music_prev, self.music_play, self.music_next):
                    button.set_sensitive(True)
                self.music_button.set_tooltip_text(f"{title} · {artist} · {player} · {status}\nLewy klik na przyciskach: sterowanie · przeciągnij suwak, aby przewinąć · prawy klik: więcej")
            else:
                self._music_position_seconds = 0.0
                self._music_duration_seconds = 0.0
                self._music_is_playing = False
                self.music_label.set_text("Brak muzyki")
                self.music_progress.set_range(0.0, 1.0)
                self.music_progress.set_value(0.0)
                self.music_progress.set_sensitive(False)
                self.music_time.set_text("0:00 / 0:00")
                self.music_play.set_image(Gtk.Image.new_from_icon_name("media-playback-start-symbolic", Gtk.IconSize.MENU))
                self.music_play.set_tooltip_text("Brak aktywnego odtwarzacza")
                for button in (self.music_prev, self.music_play, self.music_next):
                    button.set_sensitive(False)
                suffix = f" ({error})" if error else ""
                self.music_button.set_tooltip_text("Brak aktywnego utworu" + suffix + " · playerctl/MPRIS")
        finally:
            self._music_updating = False
        return False

    def _update_music_progress(self):
        if getattr(self.app, "_shutdown_started", False):
            return False
        if not self.app.settings.get("music_widget_enabled", True):
            return True
        if getattr(self.app, "_fullscreen_suppressed", False) or self._music_seek_pending:
            return True
        if not self.music_state or not getattr(self, "_music_duration_seconds", 0):
            return True
        position = float(self._music_position_seconds)
        if getattr(self, "_music_is_playing", False):
            position += max(0.0, time.monotonic() - self._music_position_clock)
        duration = float(self._music_duration_seconds)
        position = min(duration, max(0.0, position))
        self._music_updating = True
        try:
            self.music_progress.set_value(position)
            self.music_time.set_text(f"{format_media_time(position)} / {format_media_time(duration)}")
        finally:
            self._music_updating = False
        return True

    def _music_seek_changed(self, scale):
        if self._music_updating or not self.music_state:
            return False
        self._music_seek_pending = True
        self.music_time.set_text(
            f"{format_media_time(scale.get_value())} / {format_media_time(getattr(self, '_music_duration_seconds', 0))}"
        )
        return False

    def _music_seek_commit(self, _scale, _event):
        if self._music_seek_pending and self.music_state and self.music_state.get("player"):
            seconds = max(0.0, float(self.music_progress.get_value()))
            command = ["playerctl", "--player", str(self.music_state["player"]), "position", f"{seconds:.3f}"]
            try:
                subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self._music_position_seconds = seconds
                self._music_position_clock = time.monotonic()
            except OSError as exc:
                self.app.notify(f"Nie udało się przewinąć utworu: {exc}")
            self._music_seek_pending = False
            GLib.timeout_add(350, self._tick_music_once)
        return False

    def _player_action(self, action):
        if not shutil.which("playerctl"):
            self.app.notify("Brakuje playerctl. Doinstaluj pakiet playerctl.")
            return
        command = ["playerctl"]
        if self.music_state and self.music_state.get("player"):
            command.extend(["--player", str(self.music_state["player"])])
        action_text = str(action)
        if action_text.startswith(("volume ", "shuffle ", "loop ")):
            command.extend(action_text.split())
        else:
            command.append(action_text)
        try:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            GLib.timeout_add(450, self._tick_music_once)
        except OSError as exc:
            self.app.notify(f"Nie udało się sterować odtwarzaczem: {exc}")

    def _tick_music_once(self):
        self._tick_music()
        return False

    def _music_toggle(self, *_args):
        self._player_action("play-pause")

    def _music_context(self, _button, event):
        if getattr(event, "button", 0) != 3:
            return False
        menu = Gtk.Menu()
        for label, action in (("Poprzedni utwór", "previous"), ("Odtwórz / wstrzymaj", "play-pause"), ("Następny utwór", "next")):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda *_args, command=action: self._player_action(command))
            menu.append(item)
        menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(menu, "Głośniej", lambda: self._player_action("volume 0.05+"))
        self._add_menu_item(menu, "Ciszej", lambda: self._player_action("volume 0.05-"))
        self._add_menu_item(menu, "Wycisz", lambda: self._player_action("volume 0"))
        menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(menu, "Losowo · przełącz", lambda: self._player_action("shuffle Toggle"))
        repeat_menu = Gtk.MenuItem(label="Powtarzanie")
        repeat_submenu = Gtk.Menu()
        for label, command in (("Wyłącz", "loop None"), ("Utwór", "loop Track"), ("Playlista", "loop Playlist")):
            option = Gtk.MenuItem(label=label)
            option.connect("activate", lambda *_args, value=command: self._player_action(value))
            repeat_submenu.append(option)
        repeat_menu.set_submenu(repeat_submenu)
        menu.append(repeat_menu)
        menu.append(Gtk.SeparatorMenuItem())
        refresh = Gtk.MenuItem(label="Odśwież informacje o utworze")
        refresh.connect("activate", lambda *_: self._tick_music())
        menu.append(refresh)
        menu_popup(menu, _button, event)
        return True

    def _append_icon(self, item):
        icon = DockIcon(item, self.app)
        self.icons.append(icon)
        self.icon_row.pack_start(icon, False, False, 0)
        icon.show_all()

    def _position_initial(self, *_args):
        GLib.idle_add(self._measure_and_position)

    def _measure_and_position(self):
        self.app.refresh_monitor()
        width = max(100, int(getattr(self, "dock_width", min(760, self.app.monitor.width * .68))))
        height = self.dock_height if self.dock_height > 20 else 36
        was_shown = bool(getattr(self, "is_shown", False))
        self.visible_y = self.app.monitor.y + self.app.monitor.height - height
        self.hidden_y = self.app.monitor.y + self.app.monitor.height - 2
        target_y = self.visible_y if was_shown or not self.app.settings.get("dock_auto_hide", True) else self.hidden_y
        self.current_y = target_y
        self.move(self.app.monitor.x + max(0, (self.app.monitor.width - width) // 2), target_y)
        return False

    def apply_scale(self):
        self.dock_height = self.app.dock_height()
        max_width = min(760, int(self.app.monitor.width * min(.78, float(self.app.settings.get("dock_width_ratio", .70)))))
        self.dock_width = max_width
        self.set_size_request(max_width, self.dock_height)
        self.resize(max_width, self.dock_height)
        factor = self.app.dock_scale_factor()
        utility_size = max(20, round(26 * factor))
        for button in getattr(self, "utility_buttons", []):
            button.set_size_request(utility_size, utility_size)
        self._apply_music_visibility()
        self.music_button.set_size_request(max(220, round(252 * factor)), max(32, round(36 * factor)))
        divider_height = max(16, round(22 * factor))
        for divider in getattr(self, "dividers", []):
            divider.set_size_request(1, divider_height)
        self.workspace_switcher.refresh()
        self._measure_and_position()
        self.app.rebuild_icons()

    def _tick_clock(self):
        self.clock.set_text(time.strftime("%a  %d %b   %H:%M"))
        return True

    def _pointer_enter(self, *_args):
        if self.hide_timer:
            remove_glib_source(self.hide_timer); self.hide_timer = None
        self.show_dock()
        return False

    def _pointer_leave(self, *_args):
        if bool(self.app.settings.get("dock_auto_hide", True)):
            self._schedule_hide()
        return False

    def _schedule_hide(self):
        if not bool(self.app.settings.get("dock_auto_hide", True)):
            return False
        if self.hide_timer:
            remove_glib_source(self.hide_timer)
        delay = int(self.app.settings.get("dock_hide_delay_ms", 650))
        self.hide_timer = GLib.timeout_add(max(150, delay), self._check_hide)
        return False

    def _pointer_position(self):
        try:
            pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
            _screen, x, y = pointer.get_position()
            return x, y
        except Exception:
            return -10000, -10000

    def _check_hide(self):
        self.hide_timer = None
        x, y = self._pointer_position()
        alloc = self.get_allocation()
        left = self.app.monitor.x + max(0, (self.app.monitor.width - alloc.width) // 2)
        right = left + alloc.width
        if left - 4 <= x <= right + 4 and self.current_y - 10 <= y <= self.app.monitor.y + self.app.monitor.height:
            return False
        if Gtk.grab_get_current() is not None:
            return False
        popover = getattr(self, "_control_popover", None)
        if popover is not None and popover.get_visible():
            return False
        if getattr(self.app, "launcher_overlay", None) is not None and self.app.launcher_overlay.get_visible():
            return False
        if getattr(self.app, "window_switcher", None) is not None and self.app.window_switcher.get_visible():
            return False
        self.hide_dock()
        return False

    def show_dock(self):
        if self.is_shown:
            return
        self.is_shown = True
        self._animate_to(self.visible_y)

    def hide_dock(self):
        if not bool(self.app.settings.get("dock_auto_hide", True)):
            self.show_dock()
            return
        if not self.is_shown:
            return
        self.is_shown = False
        self._animate_to(self.hidden_y)

    def _animate_to(self, target):
        if self.app.settings.get("reduced_motion"):
            self.current_y = target
            self.move(self.app.monitor.x + max(0, (self.app.monitor.width - self.get_allocation().width) // 2), target)
            return
        self.anim_from = self.current_y
        self.anim_to = target
        self.anim_started = time.monotonic()
        if not self.animating:
            self.animating = True
            self._animation_source = GLib.timeout_add(16, self._animate_frame)

    def _animate_frame(self):
        if getattr(self.app, "_fullscreen_suppressed", False) or getattr(self.app, "_shutdown_started", False):
            self.animating = False
            self._animation_source = None
            return False
        duration = max(.16, min(.42, self.app.settings.get("animation_ms", 300) / 1000.0))
        t = min(1.0, (time.monotonic() - self.anim_started) / duration)
        # Smooth ease-out with a very small spring overshoot.
        eased = 1 - pow(1 - t, 3)
        self.current_y = int(self.anim_from + (self.anim_to - self.anim_from) * eased)
        alloc = self.get_allocation()
        self.move(self.app.monitor.x + max(0, (self.app.monitor.width - alloc.width) // 2), self.current_y)
        if t >= 1.0:
            self.animating = False
            self._animation_source = None
            return False
        return True

    def _background_press(self, _widget, event):
        if event.button == 3:
            self._dock_context_menu(event)
            return True
        return False

    def _dock_context_menu(self, event):
        menu = Gtk.Menu()
        self._add_menu_item(menu, "Preferencje Veyra Desktop…", self.app.open_preferences)
        appearance = Gtk.MenuItem(label="Wygląd")
        sub = Gtk.Menu()
        for label, mode in (("Automatycznie (system)", "system"), ("Jasny", "light"), ("Ciemny", "dark")):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda *_a, m=mode: self.app.set_theme(m))
            sub.append(item)
        appearance.set_submenu(sub); menu.append(appearance)
        menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(menu, "Przypnij aplikację…", self.app.show_launcher)
        self._add_menu_item(menu, "Odśwież ikony", self.app.rebuild_icons)
        self._add_menu_item(menu, "Ustawienia XFCE", lambda: launch_detached(["xfce4-settings-manager"]))
        self._add_menu_item(menu, "Zamknij dock i przywróć panel XFCE", self.app.quit_and_restore_panels)
        menu_popup(menu, self, event)

    @staticmethod
    def _add_menu_item(menu, label, callback):
        item = Gtk.MenuItem(label=label)
        item.connect("activate", lambda *_: callback())
        menu.append(item)

    def _open_control_center(self, widget):
        old = getattr(self, "_control_popover", None)
        if old is not None:
            was_open = old.get_visible()
            old.popdown()
            old.destroy()
            self._control_popover = None
            if was_open:
                self._schedule_hide()
                return
        popover = ControlCenter(widget, self.app, Gtk.PositionType.TOP)
        self._control_popover = popover
        popover.connect("closed", lambda *_: self._schedule_hide())
        popover.show_all()
        popover.popup()

    def _network_menu(self, widget):
        menu = Gtk.Menu()
        result = run(["nmcli", "-t", "-f", "WIFI", "g"])
        wifi_on = not (result and "disabled" in result.stdout.lower())
        state = "Włączone" if wifi_on else "Wyłączone"
        self._add_menu_item(menu, f"Wi-Fi: {state} · przełącz", lambda: run(["nmcli", "radio", "wifi", "off" if wifi_on else "on"]))
        menu.append(Gtk.SeparatorMenuItem())
        self._add_menu_item(menu, "Adresy IP i diagnostyka…", self.app.show_network_info)
        self._add_menu_item(menu, "Edytuj połączenia…", lambda: launch_detached(["nm-connection-editor"]))
        menu_popup(menu, widget)

    def _scroll_event(self, _widget, event):
        adj = self.icon_scroll.get_hadjustment()
        step = 65
        if event.direction == Gdk.ScrollDirection.UP:
            adj.set_value(adj.get_value() - step)
        elif event.direction == Gdk.ScrollDirection.DOWN:
            adj.set_value(adj.get_value() + step)
        elif event.direction == Gdk.ScrollDirection.LEFT:
            adj.set_value(adj.get_value() - step)
        elif event.direction == Gdk.ScrollDirection.RIGHT:
            adj.set_value(adj.get_value() + step)
        elif event.direction == Gdk.ScrollDirection.SMOOTH:
            deltas = event.get_scroll_deltas()
            if len(deltas) == 3:
                _success, dx, dy = deltas
            else:
                dx, dy = deltas
            delta = dx if abs(dx) > abs(dy) else dy
            adj.set_value(adj.get_value() + delta * step)
        return True

    def get_scroll_value(self):
        return self.icon_scroll.get_hadjustment().get_value()

    def set_scroll_value(self, value):
        adj = self.icon_scroll.get_hadjustment()
        adj.set_value(max(adj.get_lower(), min(adj.get_upper() - adj.get_page_size(), value)))

    def schedule_active_marker_refresh(self, *_args):
        # Keep the Wnck signal handler non-blocking and coalesce window bursts.
        if self._marker_refresh_source is None:
            self._marker_refresh_source = GLib.timeout_add(360 if self.app.settings.get("low_memory_mode", False) else 140, self._run_active_marker_refresh)
        return False

    def _run_active_marker_refresh(self):
        self._marker_refresh_source = None
        if not getattr(self.app, "_fullscreen_suppressed", False):
            self.update_active_markers()
        return False

    def update_active_markers(self):
        if getattr(self.app, "_fullscreen_suppressed", False):
            return False
        windows = self.app.wnck_screen.get_windows() or []
        active = self.app.wnck_screen.get_active_window()
        window_haystacks = []
        for win in windows:
            try:
                if win.is_skip_tasklist():
                    continue
                app = win.get_application()
                haystack = " ".join((
                    str(win.get_name() or ""),
                    str(win.get_class_group_name() or ""),
                    str(app.get_name() if app else ""),
                )).casefold()
                window_haystacks.append(haystack)
            except Exception:
                continue
        active_info = ""
        if active:
            try:
                active_app = active.get_application()
                active_info = " ".join((
                    str(active.get_name() or ""),
                    str(active.get_class_group_name() or ""),
                    str(active_app.get_name() if active_app else ""),
                )).casefold()
            except Exception:
                active_info = str(active.get_name() or "").casefold()
        signature = (tuple(window_haystacks), active_info)
        if signature == self._marker_signature:
            return False
        self._marker_signature = signature

        for icon in self.icons:
            terms = [str(x).casefold() for x in icon.item.get("match", [])]
            is_open = any(any(term in haystack for term in terms) for haystack in window_haystacks) if terms else False
            is_active = any(term in active_info for term in terms) if terms else False
            icon.set_active(is_open or is_active)
        return False


class LauncherOverlay(Gtk.Window):
    """Compact, searchable app palette anchored to the top-left corner."""
    CATEGORIES = [
        ("Wszystko", "all", "view-grid-symbolic"),
        ("Internet", "internet", "web-browser-symbolic"),
        ("Multimedia", "media", "applications-multimedia-symbolic"),
        ("Pliki", "files", "folder-symbolic"),
        ("Narzędzia", "tools", "applications-utilities-symbolic"),
        ("System", "system", "preferences-system-symbolic"),
    ]

    def __init__(self, app: "MacDockApp"):
        super().__init__(title="Veyra Launcher")
        self.app = app
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_modal(False)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_transient_for(app.topbar)
        self.set_accept_focus(True)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.active_category = "all"
        self.apps: list[Gio.AppInfo] = []
        self.flow = Gtk.FlowBox()
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_max_children_per_line(4)
        self.flow.set_min_children_per_line(2)
        self.flow.set_row_spacing(8)
        self.flow.set_column_spacing(8)
        self._build()
        self.connect("key-press-event", self._key_press)
        self.connect("delete-event", self._close_event)
        self.connect("show", self._center)
        self.connect("focus-out-event", self._focus_out)

    def _build(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        panel.set_name("launcher-shell")
        self.panel = panel
        panel.set_margin_top(2)
        panel.set_margin_bottom(2)
        panel.set_margin_start(2)
        panel.set_margin_end(2)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        logo = Gtk.Image.new_from_icon_name("veyra-shell", Gtk.IconSize.DIALOG)
        logo.set_pixel_size(26)
        header.pack_start(logo, False, False, 0)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title = Gtk.Label(label="Veyra", xalign=0)
        title.get_style_context().add_class("launcher-heading")
        subtitle = Gtk.Label(label="Aplikacje i narzędzia", xalign=0)
        subtitle.get_style_context().add_class("launcher-caption")
        title_box.pack_start(title, False, False, 0)
        title_box.pack_start(subtitle, False, False, 0)
        header.pack_start(title_box, True, True, 0)
        panel_button = Gtk.Button(label="Panel")
        panel_button.get_style_context().add_class("launcher-quick")
        panel_button.connect("clicked", lambda *_: (self.hide(), self.app.open_preferences()))
        header.pack_end(panel_button, False, False, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.connect("clicked", lambda *_: self.hide())
        header.pack_end(close, False, False, 0)
        panel.pack_start(header, False, False, 0)

        self.search = Gtk.SearchEntry()
        self.search.set_name("launcher-search")
        self.search.get_style_context().add_class("launcher-search")
        self.search.set_placeholder_text("Szukaj aplikacji lub ustawień…")
        self.search.connect("search-changed", self._populate)
        panel.pack_start(self.search, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        sidebar.set_size_request(130, -1)
        for label, key, icon in self.CATEGORIES:
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class("launcher-category")
            if key == "all":
                button.get_style_context().add_class("selected")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
            row.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
            row.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            button.add(row)
            button.connect("clicked", self._select_category, key, button)
            sidebar.pack_start(button, False, False, 0)
        body.pack_start(sidebar, False, False, 0)

        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_shadow_type(Gtk.ShadowType.NONE)
        self.scroller.set_hexpand(True)
        self.scroller.set_vexpand(True)
        self.flow.set_max_children_per_line(4)
        self.scroller.add(self.flow)
        body.pack_start(self.scroller, True, True, 0)
        panel.pack_start(body, True, True, 0)

        quick = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        quick_buttons = [
            ("Internet", ["exo-open", "--launch", "WebBrowser"], "web-browser-symbolic"),
            ("Multimedia", ["exo-open", "--launch", "MediaPlayer"], "applications-multimedia-symbolic"),
            ("Pliki", ["veyra-files"], "veyra-files"),
            ("Terminal", ["veyra-terminal"], "veyra-terminal"),
            ("Pulpit", ["xfdesktop-settings"], "user-desktop-symbolic"),
            ("Ustawienia", ["xfce4-settings-manager"], "preferences-system-symbolic"),
            ("Dźwięk", ["pavucontrol"], "audio-volume-high-symbolic"),
            ("Sieć", ["nm-connection-editor"], "network-wireless-symbolic"),
            ("Veyra Forge", ["veyra-forge"], "veyra-forge"),
        ]
        for label, command, icon in quick_buttons:
            button = Gtk.Button(label=label)
            button.get_style_context().add_class("launcher-quick")
            button.connect("clicked", lambda _b, c=command, i=icon, n=label: (self.hide(), self.app.launch({"command": c, "icon": i, "name": n})))
            quick.pack_start(button, True, True, 0)
        panel.pack_start(quick, False, False, 0)
        power = Gtk.Button(label="Zasilanie  ·  Wyloguj / Uruchom ponownie / Wyłącz")
        power.get_style_context().add_class("launcher-quick")
        power.connect("clicked", self.app.show_power_menu)
        panel.pack_start(power, False, False, 0)
        self.add(panel)

    def _center(self, *_args):
        """Place the app palette under the top-left Programs button, within the monitor."""
        self.app.refresh_monitor()
        available_w = max(300, self.app.monitor.width - 24)
        available_h = max(260, self.app.monitor.height - self.app.topbar_height() - 24)
        width = min(560, available_w)
        height = min(470, available_h)
        self.set_default_size(width, height)
        self.resize(width, height)
        self.move(self.app.monitor.x + 10, self.app.monitor.y + self.app.topbar_height() + 6)

    def _focus_out(self, *_args):
        # Give transient child menus and focus transfers time to acquire their grab.
        GLib.timeout_add(320, self._dismiss_if_outside)
        return False

    def _dismiss_if_outside(self):
        if not self.get_visible():
            return False
        grabbed = Gtk.grab_get_current()
        if grabbed is not None:
            try:
                grab_toplevel = grabbed.get_toplevel()
                if grab_toplevel == self or isinstance(grab_toplevel, Gtk.Menu):
                    return False
            except Exception:
                pass
        if not self.is_active():
            self.hide()
        return False

    def _backdrop_click(self, _widget, event):
        if event.button == 1:
            self.hide()
            return True
        return False

    def _close_event(self, *_args):
        self.hide()
        return True

    def _key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def _select_category(self, button, key, _source):
        self.active_category = key
        parent = button.get_parent()
        for child in parent.get_children():
            context = child.get_style_context()
            context.remove_class("selected")
        button.get_style_context().add_class("selected")
        self._populate()

    def _all_apps(self):
        apps = []
        try:
            for info in Gio.AppInfo.get_all():
                try:
                    if not info.should_show() or not info.get_name() or not info.get_id():
                        continue
                    apps.append(info)
                except Exception:
                    continue
        except Exception:
            pass
        # Keep one visible entry per desktop file and sort for deterministic UI.
        unique = {info.get_id(): info for info in apps}
        return sorted(unique.values(), key=lambda item: (item.get_name() or "").casefold())

    def _app_categories(self, info):
        desktop = None
        try:
            desktop = Gio.DesktopAppInfo.new(info.get_id())
        except Exception:
            return ""
        try:
            return (desktop.get_categories() or "").lower()
        except Exception:
            return ""

    def _matches_category(self, info, category):
        if category == "all":
            return True
        cats = self._app_categories(info)
        name = (info.get_name() or "").lower()
        if category == "internet":
            return any(x in cats for x in ("network", "webbrowser", "email", "chat")) or any(x in name for x in ("firefox", "chrom", "browser", "mail", "internet"))
        if category == "media":
            return any(x in cats for x in ("audio", "video", "music", "player", "disc")) or any(x in name for x in ("music", "video", "vlc", "spotify", "media"))
        if category == "files":
            return "filemanager" in cats or any(x in name for x in ("files", "file manager", "pliki", "thunar"))
        if category == "system":
            return any(x in cats for x in ("settings", "system", "hardware")) or any(x in name for x in ("setting", "ustaw", "monitor systemu"))
        if category == "tools":
            return any(x in cats for x in ("utility", "development", "office"))
        return True

    def _populate(self, *_args):
        for child in self.flow.get_children():
            self.flow.remove(child)
        if not self.apps:
            self.apps = self._all_apps()
        query = self.search.get_text().strip().casefold()
        matches = []
        for info in self.apps:
            if not self._matches_category(info, self.active_category):
                continue
            search_blob = " ".join((info.get_name() or "", info.get_executable() or "", info.get_description() or "")).casefold()
            if query and query not in search_blob:
                continue
            matches.append(info)
        for info in matches[:100]:
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class("launcher-app")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
            pixbuf = app_icon_pixbuf(info.get_icon(), 48)
            icon = Gtk.Image.new_from_pixbuf(pixbuf) if pixbuf is not None else Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
            icon.set_pixel_size(43)
            label = Gtk.Label(label=(info.get_name() or "Aplikacja")[:22])
            label.set_ellipsize(3)
            label.get_style_context().add_class("launcher-app-name")
            box.pack_start(icon, True, True, 0)
            box.pack_start(label, False, False, 0)
            button.add(box)
            button.set_tooltip_text(info.get_name() or "Aplikacja")
            button.connect("clicked", self._launch_app, info)
            button.connect("button-press-event", self._app_context, info)
            self.flow.add(button)
        self.flow.show_all()

    def _launch_app(self, _button, info):
        try:
            info.launch([], None)
            self.app.launch_feedback.play(info)
        except Exception as exc:
            self.app.notify(f"Nie udało się uruchomić {info.get_name()}: {exc}")
        self.hide()

    def _app_context(self, button, event, info):
        if event.button != 3:
            return False
        menu = Gtk.Menu()
        item = Gtk.MenuItem(label=f"Przypnij {info.get_name()} do Docka")
        item.connect("activate", lambda *_: self.app.pin_app_info(info))
        menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def show_launcher(self):
        self.apps = self._all_apps()
        self.active_category = "all"
        self.search.set_text("")
        self._populate()
        self.show_all()
        self.present()
        GLib.idle_add(self.search.grab_focus)


class OverviewOverlay(Gtk.Window):
    """Ubuntu-inspired Activities overview for live X11 windows and workspaces."""
    def __init__(self, app: "MacDockApp"):
        super().__init__(title="Veyra Shell · Aktywności")
        self.app = app
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        # No global GTK modality: the overview is full-screen only while open,
        # but must not keep an input grab after it has been dismissed.
        self.set_modal(False)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_accept_focus(True)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.windows = []
        self.cards = []
        self.preview_cache = {}
        self.frame_source = None
        self._build()
        self.connect("key-press-event", self._key_press)
        self.connect("delete-event", self._close_event)
        self.connect("show", self._center)

    def _build(self):
        overlay = Gtk.Overlay()
        backdrop = Gtk.EventBox()
        backdrop.set_name("overview-backdrop")
        backdrop.connect("button-press-event", self._backdrop_click)
        overlay.add(backdrop)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        panel.set_name("overview-shell")
        panel.set_halign(Gtk.Align.CENTER)
        panel.set_valign(Gtk.Align.CENTER)
        self.panel = panel
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        logo = Gtk.Image.new_from_icon_name("view-grid-symbolic", Gtk.IconSize.DIALOG)
        logo.set_pixel_size(30)
        header.pack_start(logo, False, False, 0)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(label="Aktywności", xalign=0)
        title.get_style_context().add_class("overview-title")
        subtitle = Gtk.Label(label="Wybierz okno, wyszukaj aplikację lub zmień obszar roboczy", xalign=0)
        subtitle.get_style_context().add_class("overview-caption")
        title_box.pack_start(title, False, False, 0)
        title_box.pack_start(subtitle, False, False, 0)
        header.pack_start(title_box, True, True, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.get_style_context().add_class("overview-close")
        close.connect("clicked", lambda *_: self.hide_overview())
        header.pack_end(close, False, False, 0)
        panel.pack_start(header, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.get_style_context().add_class("overview-search")
        self.search.set_placeholder_text("Szukaj w otwartych oknach…")
        self.search.connect("search-changed", self._filter_cards)
        panel.pack_start(self.search, False, False, 0)
        self.workspace_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        panel.pack_start(self.workspace_row, False, False, 0)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_shadow_type(Gtk.ShadowType.NONE)
        self.scroller.set_hexpand(True)
        self.scroller.set_vexpand(True)
        self.flow = Gtk.FlowBox()
        self.flow.set_name("overview-grid")
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_homogeneous(True)
        self.flow.set_max_children_per_line(4)
        self.flow.set_min_children_per_line(1)
        self.flow.set_row_spacing(12)
        self.flow.set_column_spacing(12)
        self.scroller.add(self.flow)
        panel.pack_start(self.scroller, True, True, 0)
        footer = Gtk.Label(label="Super — zamknij widok   ·   Esc — wróć   ·   Aplikacje — pełna lista programów", xalign=0)
        footer.get_style_context().add_class("overview-caption")
        panel.pack_start(footer, False, False, 0)
        overlay.add_overlay(panel)
        self.add(overlay)

    def _center(self, *_args):
        self.app.refresh_monitor()
        # Keep the inner panel inside small laptop displays as well as large monitors.
        width = max(280, self.app.monitor.width - 48)
        height = max(240, self.app.monitor.height - 48)
        self.panel.set_size_request(width, height)
        self.set_default_size(self.app.monitor.width, self.app.monitor.height)
        self.resize(self.app.monitor.width, self.app.monitor.height)
        self.move(self.app.monitor.x, self.app.monitor.y)

    def _collect_windows(self):
        # Wnck signals already keep the client list current; force_update here can re-enter it.
        result = []
        active_workspace = self.app.wnck_screen.get_active_workspace()
        for win in self.app.wnck_screen.get_windows() or []:
            try:
                if win.is_skip_tasklist():
                    continue
                if win.get_window_type() not in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG, Wnck.WindowType.UTILITY):
                    continue
                window_workspace = win.get_workspace()
                if active_workspace is not None and window_workspace not in (None, active_workspace) and not win.is_sticky():
                    continue
                result.append(win)
            except Exception:
                continue
        active = self.app.wnck_screen.get_active_window()
        result.sort(key=lambda win: 0 if win == active else (1 if not win.is_minimized() else 2))
        return result

    def _workspace_name(self, win):
        try:
            ws = win.get_workspace()
            if ws is None:
                return "Wszystkie pulpity"
            spaces = self.app.wnck_screen.get_workspaces() or []
            index = spaces.index(ws)
            return ws.get_name() or f"Pulpit {index + 1}"
        except Exception:
            return "Pulpit"

    def _capture_preview(self, win):
        """Best-effort root-window crop; fall back to the app icon if X11 disallows it."""
        try:
            if self.app.settings.get("low_memory_mode", False) or win.is_minimized():
                return None
            root = Gdk.get_default_root_window()
            if root is None:
                return None
            x, y, width, height = [int(v) for v in win.get_geometry()]
            root_w, root_h = root.get_width(), root.get_height()
            x = max(0, min(x, root_w - 1)); y = max(0, min(y, root_h - 1))
            width = max(1, min(width, root_w - x)); height = max(1, min(height, root_h - y))
            if width < 24 or height < 24:
                return None
            pix = Gdk.pixbuf_get_from_window(root, x, y, width, height)
            if pix is None:
                return None
            scale = min(252.0 / pix.get_width(), 132.0 / pix.get_height())
            return pix.scale_simple(max(1, int(pix.get_width() * scale)), max(1, int(pix.get_height() * scale)), GdkPixbuf.InterpType.BILINEAR)
        except Exception:
            return None

    def _render(self):
        for child in self.flow.get_children():
            self.flow.remove(child)
        self.cards.clear()
        query = self.search.get_text().strip().casefold()
        active = self.app.wnck_screen.get_active_window()
        for win in self.windows:
            try:
                title = win.get_name() or "Okno bez nazwy"
                application = win.get_application()
                app_name = application.get_name() if application else "Aplikacja"
                if query and query not in (title + " " + app_name).casefold():
                    continue
                card = Gtk.Button()
                card.set_relief(Gtk.ReliefStyle.NONE)
                card.get_style_context().add_class("overview-card")
                content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
                try:
                    preview_key = int(win.get_xid())
                except Exception:
                    preview_key = id(win)
                preview = self.preview_cache.get(preview_key)
                if preview is not None:
                    image = Gtk.Image.new_from_pixbuf(preview)
                else:
                    try:
                        icon = win.get_icon() or win.get_mini_icon()
                        image = Gtk.Image.new_from_pixbuf(icon.scale_simple(64, 64, GdkPixbuf.InterpType.BILINEAR)) if icon else Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
                    except Exception:
                        image = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
                image.set_size_request(252, 132)
                image.set_valign(Gtk.Align.CENTER)
                image.get_style_context().add_class("overview-preview")
                name = Gtk.Label(label=title[:42], xalign=0)
                name.set_ellipsize(3)
                name.get_style_context().add_class("overview-window-title")
                meta_text = self._workspace_name(win)
                if win.is_minimized():
                    meta_text += " · zminimalizowane"
                if win == active:
                    meta_text += " · aktywne"
                meta = Gtk.Label(label=meta_text, xalign=0)
                meta.get_style_context().add_class("overview-window-meta")
                content.pack_start(image, True, True, 0)
                content.pack_start(name, False, False, 0)
                content.pack_start(meta, False, False, 0)
                card.add(content)
                card.connect("clicked", self._activate, win)
                card.connect("button-press-event", self._card_context, win)
                self.flow.add(card)
                self.cards.append((card, win))
            except Exception:
                continue
        self.flow.show_all()
        self._render_workspaces()

    def _render_workspaces(self):
        for child in self.workspace_row.get_children():
            self.workspace_row.remove(child)
        active = self.app.wnck_screen.get_active_workspace()
        all_windows = self.app.wnck_screen.get_windows() or []
        for index, workspace in enumerate(self.app.wnck_screen.get_workspaces() or []):
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_size_request(142, 54)
            button.get_style_context().add_class("overview-workspace")
            if workspace == active:
                button.get_style_context().add_class("active")
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            title = Gtk.Label(label=workspace.get_name() or f"Pulpit {index + 1}")
            title.set_ellipsize(3)
            content.pack_start(title, False, False, 0)
            icon_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
            shown = 0
            for win in all_windows:
                try:
                    if win.is_skip_tasklist() or (win.get_workspace() != workspace and not win.is_sticky()):
                        continue
                    pix = win.get_mini_icon() or win.get_icon()
                    if pix is not None and shown < 5:
                        icon_row.pack_start(Gtk.Image.new_from_pixbuf(pix.scale_simple(16, 16, GdkPixbuf.InterpType.BILINEAR)), False, False, 0)
                        shown += 1
                except Exception:
                    continue
            if shown == 0:
                icon_row.pack_start(Gtk.Image.new_from_icon_name("user-desktop-symbolic", Gtk.IconSize.MENU), False, False, 0)
            content.pack_start(icon_row, False, False, 0)
            button.add(content)
            button.set_tooltip_text(f"Przejdź do {workspace.get_name() or ('pulpitu ' + str(index + 1))}")
            button.connect("clicked", self._select_workspace, workspace)
            self.workspace_row.pack_start(button, False, False, 0)
        apps_button = Gtk.Button()
        apps_button.set_relief(Gtk.ReliefStyle.NONE)
        apps_button.get_style_context().add_class("overview-workspace")
        apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        apps_box.pack_start(Gtk.Image.new_from_icon_name("view-grid-symbolic", Gtk.IconSize.MENU), False, False, 0)
        apps_box.pack_start(Gtk.Label(label="Aplikacje"), False, False, 0)
        apps_button.add(apps_box)
        apps_button.set_tooltip_text("Otwórz wszystkie aplikacje")
        apps_button.connect("clicked", lambda *_: (self.hide_overview(), self.app.show_launcher()))
        self.workspace_row.pack_start(apps_button, False, False, 0)
        self.workspace_row.show_all()

    def _select_workspace(self, _button, workspace):
        try:
            workspace.activate(wnck_timestamp())
        except Exception as exc:
            self.app.notify(f"Nie udało się przełączyć pulpitu: {exc}")
            return

    def _refresh_workspace_view(self):
        if not self.get_visible():
            return False
        self.windows = self._collect_windows()
        self.preview_cache = {}
        for win in self.windows:
            try:
                key = int(win.get_xid())
            except Exception:
                key = id(win)
            self.preview_cache[key] = self._capture_preview(win)
        self._render()
        return False

    def _filter_cards(self, *_args):
        self._render()

    def _live_window(self, win_or_xid):
        try:
            xid = int(win_or_xid.get_xid()) if hasattr(win_or_xid, "get_xid") else int(win_or_xid)
            return self.app.topbar._find_live_window(xid)
        except Exception:
            return None

    def _activate(self, _button, win_or_xid):
        live = self._live_window(win_or_xid)
        self.hide_overview()
        if live is not None:
            self.app.activate_window(live)
        else:
            self.app.notify("To okno zostało już zamknięte.")

    def _card_context(self, _button, event, win):
        if event.button != 3:
            return False
        try:
            xid = int(win.get_xid())
        except Exception:
            return True
        menu = Gtk.Menu()
        item = Gtk.MenuItem(label="Uaktywnij okno")
        item.connect("activate", lambda *_: self._activate(None, xid)); menu.append(item)
        item = Gtk.MenuItem(label="Minimalizuj")
        item.connect("activate", lambda *_: self._minimize_from_overview(xid)); menu.append(item)
        item = Gtk.MenuItem(label="Maksymalizuj / przywróć rozmiar")
        item.connect("activate", lambda *_: self._toggle_maximize(xid)); menu.append(item)
        item = Gtk.MenuItem(label="Zamknij")
        item.connect("activate", lambda *_: self._close_from_overview(xid)); menu.append(item)
        menu_popup(menu, _button, event)
        return True

    def _toggle_maximize(self, xid):
        live = self._live_window(xid)
        if live is not None:
            live.unmaximize() if live.is_maximized() else live.maximize()

    def _minimize_from_overview(self, xid):
        live = self._live_window(xid)
        self.hide_overview()
        if live is not None:
            self.app.minimize_window(live)

    def _close_from_overview(self, xid):
        live = self._live_window(xid)
        self.hide_overview()
        if live is not None:
            live.close(wnck_timestamp())

    def show_overview(self):
        if self.get_visible():
            self.hide_overview()
            return
        if self.app.launcher_overlay.get_visible():
            self.app.launcher_overlay.hide()
        if self.app.window_switcher.get_visible():
            self.app.window_switcher.hide()
        self.windows = self._collect_windows()
        self.preview_cache = {}
        for win in self.windows:
            try:
                key = int(win.get_xid())
            except Exception:
                key = id(win)
            self.preview_cache[key] = self._capture_preview(win)
        self.search.set_text("")
        self._render()
        self.app.topbar.hide()
        # Keep the dock window mapped at the edge so its hover sensor still works
        # after the overview is dismissed.
        self.app.dock.hide_dock()
        self.set_opacity(0.0)
        self.show_all()
        self.fullscreen()
        self.present()
        started = time.monotonic()
        def reveal():
            if not self.get_visible():
                self.frame_source = None
                return False
            t = min(1.0, (time.monotonic() - started) / .19)
            self.set_opacity(.98 * (1 - pow(1 - t, 3)))
            if t >= 1.0:
                self.frame_source = None
                return False
            return True
        if not self.app.settings.get("reduced_motion"):
            self.frame_source = GLib.timeout_add(16, reveal)
        else:
            self.set_opacity(1.0)
        self.search.grab_focus()

    def hide_overview(self):
        if self.frame_source is not None:
            try:
                remove_glib_source(self.frame_source)
            except Exception:
                pass
            self.frame_source = None
        self.hide()
        if not getattr(self.app, "_fullscreen_suppressed", False):
            self.app.topbar.show_all()
            self.app.topbar.refresh()
            self.app.dock.hide_dock()

    def _backdrop_click(self, _widget, event):
        if event.button == 1:
            self.hide_overview()
            return True
        return False

    def _key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide_overview()
            return True
        return False

    def _close_event(self, *_args):
        self.hide_overview()
        return True


class AppSwitcher(Gtk.Window):
    """Alt+Tab switcher with a short settle timer, suitable for repeated key taps."""
    def __init__(self, app: "MacDockApp"):
        super().__init__(title="Veyra App Switcher")
        self.app = app
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_accept_focus(True)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.windows = []
        self.index = 0
        self.commit_timer = None
        self.card_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        shell.set_name("switcher-shell")
        title = Gtk.Label(label="Przełącz aplikację")
        title.get_style_context().add_class("launcher-heading")
        shell.pack_start(title, False, False, 0)
        shell.pack_start(self.card_row, False, False, 0)
        self.add(shell)
        self.connect("key-press-event", self._key_press)

    def _collect(self):
        wins = []
        for win in self.app.wnck_screen.get_windows() or []:
            try:
                if win.is_skip_tasklist() or win.get_window_type() not in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG, Wnck.WindowType.UTILITY):
                    continue
                if win.is_minimized() or win.is_sticky() or win.get_workspace() == self.app.wnck_screen.get_active_workspace():
                    wins.append(win)
            except Exception:
                continue
        return wins[:8]

    def step(self, direction=1):
        if not self.get_visible():
            self.windows = self._collect()
            active = self.app.wnck_screen.get_active_window()
            try:
                self.index = self.windows.index(active)
            except ValueError:
                # When the previously active window is excluded, start at the
                # first item for forward switching and the last for reverse.
                self.index = -1 if direction > 0 else 0
            if len(self.windows) > 1:
                self.index = (self.index + direction) % len(self.windows)
            self._render()
            self.show_all()
            self._center()
            self.present()
        else:
            if self.windows:
                self.index = (self.index + direction) % len(self.windows)
                self._select_card()
        if self.commit_timer:
            remove_glib_source(self.commit_timer)
        self.commit_timer = GLib.timeout_add(260, self.commit)

    def _center(self):
        self.app.refresh_monitor()
        self.set_position(Gtk.WindowPosition.CENTER)

    def _render(self):
        for child in self.card_row.get_children():
            self.card_row.remove(child)
        for index, win in enumerate(self.windows[:8]):
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class("switcher-card")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
            try:
                pix = win.get_mini_icon() or win.get_icon()
                if pix:
                    image = Gtk.Image.new_from_pixbuf(pix.scale_simple(42, 42, GdkPixbuf.InterpType.BILINEAR))
                else:
                    image = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
            except Exception:
                image = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DIALOG)
            label = Gtk.Label(label=(win.get_name() or "Okno")[:19])
            label.set_ellipsize(3)
            label.get_style_context().add_class("launcher-app-name")
            box.pack_start(image, True, True, 0)
            box.pack_start(label, False, False, 0)
            button.add(box)
            button.connect("clicked", self._activate_index, index)
            self.card_row.pack_start(button, False, False, 0)
        self._select_card()
        self.show_all()

    def _select_card(self):
        for index, button in enumerate(self.card_row.get_children()):
            ctx = button.get_style_context()
            if index == self.index:
                ctx.add_class("selected")
            else:
                ctx.remove_class("selected")

    def _activate_index(self, _button, index):
        self.index = index
        self.commit()

    def _key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.commit_timer:
                remove_glib_source(self.commit_timer)
                self.commit_timer = None
            self.hide()
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.commit()
            return True
        if event.keyval == Gdk.KEY_Tab:
            self.index = (self.index + ( -1 if event.state & Gdk.ModifierType.SHIFT_MASK else 1)) % max(1, len(self.windows))
            self._select_card()
            return True
        return False

    def commit(self):
        self.commit_timer = None
        if self.windows:
            selected = self.windows[self.index % len(self.windows)]
            try:
                xid = int(selected.get_xid())
                live = self.app.topbar._find_live_window(xid)
            except Exception:
                live = None
            if live is not None:
                self.app.activate_window(live)
        self.hide()
        return False


class MinimizeAnimation:
    """Use XFWM's native iconify animation and a small dock-local spring cue.

    No overlay window is created. If the dock auto-hides, reveal it first and
    set the window's EWMH icon geometry only after the dock has reached its
    visible position; otherwise XFWM can animate toward an off-screen target.
    """
    def __init__(self, app: "MacDockApp"):
        self.app = app
        self._pending_sources: set[int] = set()

    def play(self, win):
        try:
            if getattr(self.app, "_shutdown_started", False):
                return
            target = None
            for icon in getattr(self.app.dock, "icons", []):
                try:
                    if self.app.windows_for(icon.item, [win]):
                        target = icon
                        break
                except Exception:
                    continue

            if target is None or getattr(self.app, "_fullscreen_suppressed", False):
                win.minimize()
                return

            dock = self.app.dock
            if self.app.settings.get("dock_auto_hide", True) and not dock.is_shown:
                dock.show_dock()
                deadline = time.monotonic() + 0.65
                holder = {}
                def wait_for_dock():
                    source = holder.get("source")
                    if getattr(self.app, "_shutdown_started", False):
                        self._pending_sources.discard(source)
                        return False
                    if dock.animating and time.monotonic() < deadline:
                        return True
                    self._pending_sources.discard(source)
                    self._minimize_to_target(win, target)
                    return False
                source = GLib.timeout_add(16, wait_for_dock)
                holder["source"] = source
                self._pending_sources.add(source)
                GLib.timeout_add(850, self._schedule_dock_hide)
                return

            self._minimize_to_target(win, target)
        except Exception as exc:
            self.app.notify(f"Nie udało się zminimalizować okna: {exc}")

    def _minimize_to_target(self, win, target):
        try:
            if target.get_parent() is not None:
                self.app.set_minimize_icon_geometry(win, target)
            # libwnck sends the icon geometry through EWMH. XFWM/compositor owns
            # the real window animation; Veyra only animates the destination icon.
            win.minimize()
            if target.get_parent() is not None:
                GLib.timeout_add(70, lambda icon=target: (icon.pulse_minimize(), False)[1])
        except Exception as exc:
            self.app.notify(f"Nie udało się zminimalizować okna: {exc}")

    def _schedule_dock_hide(self):
        if not getattr(self.app, "_shutdown_started", False):
            self.app.dock._schedule_hide()
        return False

    def hide(self):
        for source in tuple(self._pending_sources):
            remove_glib_source(source)
        self._pending_sources.clear()

    def destroy(self):
        self.hide()


class LaunchPointerAnimation:
    """Brief dock-local launch feedback; never creates a cursor-following window."""

    def __init__(self, app):
        self.app = app

    @staticmethod
    def _normalise(value):
        text = str(value or "").strip().casefold()
        if text.endswith(".desktop"):
            text = text[:-8]
        return text.replace("_", "-").replace(" ", "-")

    @classmethod
    def _tokens(cls, target):
        values = []
        if isinstance(target, dict):
            values.extend((target.get("desktop_id"), target.get("name"), target.get("icon")))
            command = target.get("command", [])
            values.extend(command if isinstance(command, (list, tuple)) else [command])
            matches = target.get("match", [])
            values.extend(matches if isinstance(matches, (list, tuple)) else [matches])
        elif isinstance(target, str):
            values.append(target)
        else:
            for getter in ("get_id", "get_name"):
                try:
                    values.append(getattr(target, getter)())
                except Exception:
                    pass
        return {token for token in (cls._normalise(value) for value in values) if token}

    def play(self, target):
        if (not self.app.settings.get("launch_animation", True)
                or self.app.settings.get("reduced_motion", False)
                or getattr(self.app, "_shutdown_started", False)
                or getattr(self.app, "_fullscreen_suppressed", False)):
            return
        dock = getattr(self.app, "dock", None)
        if dock is None:
            return

        matched = None
        if isinstance(target, dict):
            try:
                target_key = self.app.launcher_key(target)
                matched = next((icon for icon in dock.icons
                                if icon.item is target or self.app.launcher_key(icon.item) == target_key), None)
            except Exception:
                matched = None

        if matched is None:
            wanted = self._tokens(target)
            if wanted:
                for icon in dock.icons:
                    if wanted.intersection(self._tokens(icon.item)):
                        matched = icon
                        break
        if matched is not None:
            matched.pulse_launch()

    def stop(self):
        dock = getattr(self.app, "dock", None)
        for icon in getattr(dock, "icons", []):
            icon.clear_launch_pulse()


class MacDockApp:
    def __init__(self):
        desktop_names = {part.casefold() for part in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if part}
        self.desktop_session_mode = (
            os.environ.get("VEYRA_SESSION_MODE") == "desktop"
            or os.environ.get("XDG_SESSION_DESKTOP", "").casefold() == "veyra"
            or "veyra" in desktop_names
        )
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        loaded_launchers = load_json(LAUNCHERS_FILE, DEFAULT_LAUNCHERS)
        if not isinstance(loaded_launchers, list):
            loaded_launchers = DEFAULT_LAUNCHERS
        self.launchers = [item for item in loaded_launchers if isinstance(item, dict) and item.get("name") and item.get("command")]
        if not any("veyra-forge" in str(item.get("command", [])) for item in self.launchers):
            self.launchers.append({"name": "Veyra Forge", "icon": "veyra-forge", "command": ["veyra-forge"], "match": ["veyra-forge", "veyra forge"]})
        for name, icon, command, match in (
            ("Veyra Wallpaper", "veyra-wallpaper", ["veyra-wallpaper"], ["veyra-wallpaper", "veyra wallpaper"]),
            ("Veyra Images", "veyra-images", ["veyra-images"], ["veyra-images", "veyra images"]),
        ):
            if not any(command[0] in str(item.get("command", [])) for item in self.launchers):
                self.launchers.append({"name": name, "icon": icon, "command": command, "match": match})
        # Migrate only the bundled default launchers; preserve user-added pins and their order.
        for item in self.launchers:
            command = item.get("command", [])
            if command == ["thunar"] and item.get("name", "").casefold() == "pliki":
                item.update({"name": "Veyra Files", "icon": "veyra-files", "command": ["veyra-files"], "match": ["veyra-files", "veyra files"]})
            elif command == ["xfce4-terminal"] and item.get("name", "").casefold() == "terminal":
                item.update({"name": "Veyra Terminal", "icon": "veyra-terminal", "command": ["veyra-terminal"], "match": ["veyra-terminal", "veyra terminal"]})
        loaded_settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        self.settings = {**DEFAULT_SETTINGS, **loaded_settings} if isinstance(loaded_settings, dict) else DEFAULT_SETTINGS.copy()
        # Move the old private 0.10 channel to the public desktop repository once.
        if not self.settings.get("update_public_repo_v011_migrated"):
            old_repo = str(self.settings.get("update_repo", "") or "").strip()
            if old_repo in ("", "Johnecky7/Veyra"):
                self.settings["update_repo"] = "Johnecky7/Veyra-Desktop"
            self.settings["update_public_repo_v011_migrated"] = True
        self.settings.setdefault("weather_display_mode", "inline")
        # 0.12.4: move the old floating weather card into the top bar once.
        # Keep the weather enabled by default; the user can still hide it later.
        if not self.settings.get("weather_inline_v0124_migrated"):
            self.settings["weather_enabled"] = True
            self.settings["weather_display_mode"] = "inline"
            self.settings["weather_inline_v0124_migrated"] = True
        if not self.settings.get("dock_layout_v0124_migrated"):
            self.settings["dock_width_ratio"] = 0.72
            self.settings["dock_layout_v0124_migrated"] = True
        # 0.12.5: restore the original compact 0.12.3 dock proportions once.
        if not self.settings.get("dock_layout_v0125_restored"):
            self.settings["dock_width_ratio"] = 0.60
            self.settings["dock_layout_v0125_restored"] = True
        # 0.12.8: widen the classic dock horizontally only. Keep its height,
        # vertical anchor, icon sizes and vertical spacing unchanged.
        if not self.settings.get("dock_width_v0128_migrated"):
            self.settings["dock_width_ratio"] = 0.70
            self.settings["dock_width_v0128_migrated"] = True
        self.settings.setdefault("music_widget_enabled", True)
        self.settings.setdefault("launch_animation", True)
        self.settings["gpu_monitor_enabled"] = False
        if not self.settings.get("weather_v0123_migrated"):
            # Earlier builds cached a single IP provider's coordinates indefinitely.
            # Refresh once through the provider-fallback resolver and turn the HUD on.
            self.settings["weather_enabled"] = True
            self.settings["weather_latitude"] = None
            self.settings["weather_longitude"] = None
            self.settings["weather_geo_provider"] = ""
            self.settings["weather_geo_updated"] = 0
            self.settings["weather_v0123_migrated"] = True
        # Activate the custom black Veyra pointer once on upgrade; later choices
        # (including "Systemowy") are respected and are not overwritten.
        if not self.settings.get("cursor_v091_migrated"):
            if self.settings.get("cursor_theme", "system") == "system":
                self.settings["cursor_theme"] = "Veyra-Obsidian"
            self.settings["cursor_v091_migrated"] = True
        # 0.12.10: use the native static Xcursor artwork only; never restore a pointer trail.
        if not self.settings.get("cursor_trail_v01210_disabled"):
            self.settings["pointer_trail"] = False
            self.settings["cursor_trail_v01210_disabled"] = True
        # 0.8 migration: enable the requested desktop HUD once, then respect later user choices.
        if not self.settings.get("performance_v080_migrated"):
            self.settings["weather_enabled"] = True
            self.settings["gpu_monitor_enabled"] = True
            self.settings["low_memory_mode"] = True
            self.settings["performance_v080_migrated"] = True
        self.settings["gpu_monitor_enabled"] = False
        # First-run Veyra Aurora wallpaper. Preserve a photo/video selected in
        # Veyra Wallpaper even if the user opened that companion app before the shell.
        if not self.settings.get("wallpaper_v080_initialized"):
            default_wallpaper = DATA_DIR / "assets" / "wallpapers" / "veyra-aurora-light.jpg"
            candidate = Path(str(self.settings.get("wallpaper_file") or "")).expanduser()
            if self.settings.get("wallpaper_mode") == "video":
                frames = self.settings.get("wallpaper_playlist", [])
                if frames:
                    candidate = Path(str(frames[int(self.settings.get("wallpaper_index", 0)) % len(frames)]))
            if not candidate.is_file():
                candidate = default_wallpaper
                self.settings.update({
                    "wallpaper_enabled": True, "wallpaper_mode": "ambient",
                    "wallpaper_playlist": [str(DATA_DIR / "assets" / "wallpapers" / name) for name in (
                        "veyra-aurora-light.jpg", "veyra-aurora-dawn.jpg", "veyra-aurora-night.jpg")],
                    "wallpaper_index": 0,
                })
            if candidate.is_file():
                wallpaper_ctl = DATA_DIR / "wallpaperctl.py"
                try:
                    result = subprocess.run([sys.executable, str(wallpaper_ctl), "apply", str(candidate)],
                                            capture_output=True, text=True, timeout=12, check=False)
                    if result.returncode == 0:
                        self.settings.update({"wallpaper_file": str(candidate), "wallpaper_v080_initialized": True})
                except (OSError, subprocess.TimeoutExpired):
                    pass
        # Fail-safe: never create a fullscreen pointer overlay. On some XFCE/X11
        # compositor combinations even an empty input shape can intercept clicks.
        # Keep the setting off across upgrades; panel-local animations remain active.
        self.settings["pointer_trail"] = False
        self.settings.pop("window_motion", None)  # 0.9 removes the misleading opacity-only Wobble option.
        self.settings["pointer_trail_disabled_safety_v076"] = True
        save_json(SETTINGS_FILE, self.settings)
        self.settings["topbar_scale"] = int(max(70, min(115, self.settings.get("topbar_scale", 88))))
        self.settings["dock_scale"] = int(max(65, min(120, self.settings.get("dock_scale", 88))))
        self.settings["dock_icon_size"] = int(max(18, min(36, self.settings.get("dock_icon_size", 25))))
        if self.settings.get("icon_theme") not in ("system", "Papirus", "Veyra"):
            self.settings["icon_theme"] = "system"
        # Cursor theme commands are started asynchronously after GTK objects
        # exist; never block shell startup on xfconf/gsettings subprocesses.
        self._cursor_apply_running = False
        self._cursor_apply_pending = False
        self.apply_icon_theme()
        save_json(LAUNCHERS_FILE, self.launchers)
        save_json(SETTINGS_FILE, self.settings)
        self.theme = detect_theme(self.settings)
        self._theme_choice = self.settings.get("theme", "system")
        self._rainbow_hue = 0.0
        self.rainbow_source = None
        add_css(self.theme, self.settings)
        self.wnck_screen = Wnck.Screen.get_default()
        self.wnck_screen.force_update()
        self.monitor = None
        self.refresh_monitor()
        self.last_workspace = self._workspace_index()
        self.audio_pending: dict[str, int] = {}
        self.transition = WorkspaceTransition(self)
        self.dock = MacDockWindow(self)
        self.topbar = TopBar(self)
        self.launcher_overlay = LauncherOverlay(self)
        self.overview = OverviewOverlay(self)
        self.window_switcher = AppSwitcher(self)
        self.minimize_overlay = MinimizeAnimation(self)
        self.launch_feedback = LaunchPointerAnimation(self)
        self.pointer_fx = None  # Fullscreen cursor overlays are disabled for input safety.
        self.cursor_shake_process = None
        self.control_sock = None
        self.control_poll = None
        self.start_control_socket()
        self._sync_rainbow_animation()
        self._workspace_change_source = None
        self.wnck_screen.connect("active-workspace-changed", self._workspace_changed)
        # A dock/top-bar window marked _NET_WM_STATE_ABOVE can cover exclusive
        # fullscreen games. Watch the focused Wnck window and unmap the shell UI
        # while a real fullscreen client is active.
        self._shutdown_started = False
        self._apply_cursor_settings_async()
        self._fullscreen_suppressed = False
        self._fullscreen_candidate = None
        self._fullscreen_candidate_since = 0.0
        self._fullscreen_query_errors = 0
        self._fullscreen_event_source = None
        self.wnck_screen.connect("active-window-changed", self._schedule_fullscreen_check)
        self.wnck_screen.connect("window-opened", self._track_fullscreen_window)
        self.wnck_screen.connect("window-closed", self._schedule_fullscreen_check)
        for fullscreen_window in self.wnck_screen.get_windows() or []:
            self._track_fullscreen_window(self.wnck_screen, fullscreen_window)
        self._fullscreen_watch_source = GLib.timeout_add(
            350 if self.settings.get("low_memory_mode", False) else 180,
            self._watch_fullscreen_window,
        )
        # Poll the bottom edge so the auto-hidden dock can be revealed reliably
        # even when the off-screen 2px dock sensor misses an EnterNotify event.
        edge_interval = 700 if self.settings.get("low_memory_mode", False) else 420
        self.edge_watch_source = GLib.timeout_add(edge_interval, self._watch_dock_edge)
        self.ui_refresh_interval = 12000 if self.settings.get("low_memory_mode", False) else 8000
        self.ui_refresh_source = GLib.timeout_add(self.ui_refresh_interval, self.refresh_ui)
        self.weather_source = None
        self._weather_fetching = False
        self._sync_weather_timer()
        self.wallpaper_source = None
        self._wallpaper_fetching = False
        self._sync_wallpaper_cycle()
        cached_update = self.settings.get("update_cache", {})
        self._update_info = cached_update if isinstance(cached_update, dict) and cached_update.get("update_available") else None
        self._update_checking = False
        self._update_check_queue = []
        self._set_update_indicator(bool(self.settings.get("update_available_version")), str(self.settings.get("update_available_version") or ""))
        self._update_timer = GLib.timeout_add_seconds(12, self._startup_update_check)
        # GitHub Releases are lightweight metadata. Poll every three minutes so
        # a published update appears quickly without hammering the API.
        self._update_periodic_source = GLib.timeout_add_seconds(180, self._periodic_update_check)

    def apply_icon_theme(self):
        """Use a private Gtk.IconTheme so Veyra never changes XFCE's global setting."""
        global _VEYRA_ICON_THEME
        try:
            theme = Gtk.IconTheme.new()
            theme.set_screen(Gdk.Screen.get_default())
            selected = self.settings.get("icon_theme", "system")
            theme.set_custom_theme("Papirus" if selected == "Papirus" else "Veyra" if selected == "Veyra" else None)
            if selected not in ("Papirus", "Veyra") or theme.has_icon("folder"):
                _VEYRA_ICON_THEME = theme
                icon_pixbuf.cache_clear()
            else:
                _VEYRA_ICON_THEME = Gtk.IconTheme.get_default()
        except Exception:
            _VEYRA_ICON_THEME = Gtk.IconTheme.get_default()

    def topbar_scale_factor(self) -> float:
        return max(0.70, min(1.15, float(self.settings.get("topbar_scale", 88)) / 100.0))

    def dock_scale_factor(self) -> float:
        return max(0.65, min(1.20, float(self.settings.get("dock_scale", 88)) / 100.0))

    def topbar_height(self) -> int:
        return max(30, min(42, round(38 * self.topbar_scale_factor())))

    def dock_height(self) -> int:
        # Lift the complete classic dock by increasing its anchored window height.
        # _measure_and_position() keeps the lower edge flush with the screen, so
        # the extra 9 px at the default scale grows upward, not away from the edge.
        return max(40, min(64, round(62 * self.dock_scale_factor())))

    def _sync_rainbow_animation(self):
        enabled = self.settings.get("panel_style") == "rainbow" and bool(self.settings.get("rainbow_animate")) and not self.settings.get("reduced_motion")
        if enabled and self.rainbow_source is None and not getattr(self, "_fullscreen_suppressed", False):
            self.rainbow_source = GLib.timeout_add(650, self._animate_rainbow)
        elif not enabled and self.rainbow_source is not None:
            try:
                remove_glib_source(self.rainbow_source)
            except Exception:
                pass
            self.rainbow_source = None
            apply_panel_appearance(self.settings, self._rainbow_hue)

    def _animate_rainbow(self):
        if (self.settings.get("panel_style") != "rainbow" or not self.settings.get("rainbow_animate")
                or self.settings.get("reduced_motion") or self._fullscreen_suppressed):
            self.rainbow_source = None
            return False
        self._rainbow_hue = (self._rainbow_hue + 5.5) % 360.0
        apply_panel_appearance(self.settings, self._rainbow_hue)
        return True

    def _window_is_fullscreen(self, window) -> bool:
        """Return True only for a real app/game covering the monitor.

        XFCE's desktop window can be the active Wnck window while the user is
        looking at an empty desktop. It covers the whole screen geometrically,
        so geometry-only detection used to hide Veyra on the desktop itself.
        Restrict detection to normal application windows before checking EWMH
        fullscreen or borderless-fullscreen geometry.
        """
        if window is None:
            return False
        try:
            if window.get_window_type() != Wnck.WindowType.NORMAL:
                return False
            if window.is_skip_tasklist() or window.is_minimized():
                return False
            active_workspace = self.wnck_screen.get_active_workspace()
            window_workspace = window.get_workspace()
            if (active_workspace is not None and window_workspace is not None
                    and window_workspace != active_workspace and not window.is_sticky()):
                return False
        except Exception:
            # If libwnck cannot identify the type/state, fail open: never hide the shell.
            return False

        try:
            ewmh_fullscreen = bool(window.is_fullscreen())
        except Exception:
            try:
                fullscreen_flag = getattr(Wnck.WindowState, "FULLSCREEN", None)
                ewmh_fullscreen = bool(fullscreen_flag is not None and (window.get_state() & fullscreen_flag))
            except Exception:
                ewmh_fullscreen = False

        if ewmh_fullscreen:
            return True
        try:
            # Skip-tasklist helper windows (desktop surfaces, panels, launchers)
            # are not games; do not infer fullscreen from their geometry.
            if window.is_skip_tasklist():
                return False
        except Exception:
            pass

        # Borderless fullscreen games often omit _NET_WM_STATE_FULLSCREEN.
        # Require near-total coverage in both dimensions; maximized windows that
        # respect the top-bar work-area strut must not trigger panel suppression.
        try:
            x, y, width, height = [int(value) for value in window.get_geometry()]
            display = Gdk.Display.get_default()
            geometries = []
            if display is not None:
                for index in range(display.get_n_monitors()):
                    monitor = display.get_monitor(index)
                    if monitor is not None:
                        geometries.append(monitor.get_geometry())
            if not geometries and self.monitor is not None:
                geometries = [self.monitor]

            # Borderless fullscreen can target a secondary display. Evaluate
            # each monitor independently instead of assuming the primary one.
            return is_borderless_fullscreen_geometry(x, y, width, height, geometries)
        except Exception:
            return False

    def _schedule_fullscreen_check(self, *_args):
        """React to focus/state changes without querying Wnck inside its signal."""
        if getattr(self, "_fullscreen_event_source", None) is None:
            self._fullscreen_event_source = GLib.idle_add(self._run_fullscreen_event_check)
        return False

    def _run_fullscreen_event_check(self):
        self._fullscreen_event_source = None
        self._watch_fullscreen_window()
        return False

    def _track_fullscreen_window(self, _screen, window):
        try:
            window.connect("state-changed", self._schedule_fullscreen_check)
        except Exception:
            pass
        self._schedule_fullscreen_check()
        return False

    def _watch_fullscreen_window(self):
        """Poll frequently, recover on Wnck errors and debounce actual transitions."""
        if getattr(self, "_shutdown_started", False):
            return False
        try:
            active = self.wnck_screen.get_active_window()
            fullscreen = self._window_is_fullscreen(active)
            self._fullscreen_query_errors = 0
            now = time.monotonic()
            if fullscreen == self._fullscreen_suppressed:
                self._fullscreen_candidate = None
                self._fullscreen_candidate_since = 0.0
            else:
                if self._fullscreen_candidate is not fullscreen:
                    self._fullscreen_candidate = fullscreen
                    self._fullscreen_candidate_since = now
                elif now - self._fullscreen_candidate_since >= 0.20:
                    self._set_fullscreen_suppressed(fullscreen)
                    self._fullscreen_candidate = None
                    self._fullscreen_candidate_since = 0.0
        except Exception as exc:
            self._fullscreen_query_errors = getattr(self, "_fullscreen_query_errors", 0) + 1
            if self._fullscreen_suppressed and self._fullscreen_query_errors >= 6:
                # Fail open after repeated Wnck errors; never leave Veyra hidden.
                print(f"Veyra: przywracam panele po błędach Wnck: {exc}", file=sys.stderr)
                self._set_fullscreen_suppressed(False)
                self._fullscreen_candidate = None
                self._fullscreen_candidate_since = 0.0
        return True

    def _watch_dock_edge(self):
        """Reveal the auto-hidden dock when the pointer reaches its bottom hot zone."""
        try:
            if self._fullscreen_suppressed or not self.settings.get("dock_auto_hide", True):
                return True
            if self.overview.get_visible() or self.launcher_overlay.get_visible():
                return True
            if self.dock.is_shown:
                return True
            pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
            _screen, x, y = pointer.get_position()
            monitor = self.monitor
            if monitor is None:
                return True
            # A full monitor-width 5px hot zone is easier to hit than the
            # dock window's off-screen edge, especially with scaled displays.
            bottom = monitor.y + monitor.height
            if monitor.x <= x < monitor.x + monitor.width and bottom - 5 <= y < bottom + 2:
                self.dock.show_dock()
        except Exception:
            pass
        return True

    def _set_fullscreen_suppressed(self, suppressed: bool):
        """Unmap persistent panels over fullscreen apps; restore them on exit."""
        suppressed = bool(suppressed)
        if suppressed == self._fullscreen_suppressed:
            return
        self._fullscreen_suppressed = suppressed

        if suppressed:
            # Cancel pending dock hide/show operations so no delayed animation
            # maps the dock over the game after it has been hidden.
            if self.dock.hide_timer is not None:
                try:
                    remove_glib_source(self.dock.hide_timer)
                except Exception:
                    pass
                self.dock.hide_timer = None
            if getattr(self.dock, "_animation_source", None):
                remove_glib_source(self.dock._animation_source)
                self.dock._animation_source = None
            self.dock.animating = False
            self.dock.is_shown = False
            popover = getattr(self.dock, "_control_popover", None)
            if popover is not None:
                try:
                    popover.popdown()
                except Exception:
                    pass
            self.topbar._remove_strut()
            self.topbar.set_keep_above(False)
            self.dock.set_keep_above(False)
            self.topbar.hide()
            self.topbar.weather_float_window.hide()
            self.dock.hide()
            # Workspace transitions are panel-local and never map a desktop overlay.
            if getattr(self, "transition", None) is not None:
                self.transition.hide()
            return

        # Fullscreen ended: restore the shell's regular stacking and panel geometry.
        self.refresh_monitor()
        self.topbar.set_keep_above(True)
        self.topbar.show_all()
        self.topbar._apply_weather_mode()
        self.topbar.refresh()
        GLib.timeout_add(180, self.topbar._apply_strut)

        self.dock.set_keep_above(True)
        self.dock.show_all()
        self.dock.workspace_switcher.set_visible(bool(self.settings.get("show_workspace_switcher", True)))
        self.dock.clock.set_visible(bool(self.settings.get("show_clock", True)))
        self.dock.is_shown = True
        self.dock._measure_and_position()
        if self.settings.get("dock_auto_hide", True):
            self.dock._schedule_hide()
        else:
            self.dock.show_dock()
        GLib.timeout_add(500, self.dock._tick_music_once)
        # Some X11 clients reset the Xcursor/XSettings theme on fullscreen
        # transitions. Re-apply the selected theme and restart shake-to-locate.
        GLib.timeout_add(350, self._apply_cursor_settings_async)

    def refresh_ui(self):
        # Do not enumerate Wnck windows or repaint dock indicators over a game.
        # Wnck signals trigger a fresh render as soon as fullscreen ends.
        if getattr(self, "_fullscreen_suppressed", False):
            return True
        try:
            self.dock.update_active_markers()
        except Exception:
            pass
        return True

    def start_control_socket(self):
        CONTROL_SOCKET.parent.mkdir(parents=True, exist_ok=True)
        try:
            if CONTROL_SOCKET.exists():
                CONTROL_SOCKET.unlink()
            self.control_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.control_sock.bind(str(CONTROL_SOCKET))
            os.chmod(CONTROL_SOCKET, 0o600)
            self.control_sock.setblocking(False)
            self.control_poll = GLib.timeout_add(280 if self.settings.get("low_memory_mode", False) else 90, self._poll_control_socket)
        except OSError as exc:
            print(f"Veyra Shell: nie można uruchomić kanału skrótów: {exc}", file=sys.stderr)
            if self.control_sock:
                self.control_sock.close()
                self.control_sock = None

    def _poll_control_socket(self):
        if self.control_sock is None:
            return False
        while True:
            try:
                payload = self.control_sock.recv(128).decode("utf-8", "replace").strip()
            except BlockingIOError:
                break
            except OSError:
                return True
            self.handle_control_command(payload)
        return True

    def handle_control_command(self, command):
        if command == "overview":
            self.overview.show_overview()
        elif command == "launcher":
            if self.launcher_overlay.get_visible():
                self.launcher_overlay.hide()
            else:
                self.show_launcher()
        elif command == "raise":
            if not self._fullscreen_suppressed:
                self.topbar.show_all()
                self.topbar.present()
                self.topbar.refresh()
                self.dock.show_all()
                self.dock.show_dock()
                self.dock._schedule_hide()
        elif command == "switch-next":
            self.window_switcher.step(1)
        elif command == "switch-back":
            self.window_switcher.step(-1)
        elif command == "switch-commit":
            self.window_switcher.commit()
        elif command == "reload-settings":
            self.reload_settings()
        elif command == "disable-pointer-fx":
            self.settings["pointer_trail"] = False
            save_json(SETTINGS_FILE, self.settings)
            if self.pointer_fx is not None:
                self.pointer_fx.destroy()
                self.pointer_fx = None
            self.notify("Ślad kursora został wyłączony.")
        elif command == "quit":
            self.quit_and_restore_panels()
        elif command == "open-forge":
            launch_detached([str(Path.home() / ".local" / "bin" / "veyra-forge")])

    def _apply_cursor_settings_async(self):
        """Apply the selected cursor theme off the GTK main thread."""
        if getattr(self, "_shutdown_started", False):
            return False
        cursorctl = DATA_DIR / "cursorctl.py"
        if not cursorctl.is_file():
            return False
        if getattr(self, "_cursor_apply_running", False):
            self._cursor_apply_pending = True
            return False
        self._cursor_apply_running = True
        theme = str(self.settings.get("cursor_theme", "system"))
        size = str(self.settings.get("cursor_size", 24))

        def worker():
            result_code = 1
            error_text = ""
            try:
                result = subprocess.run(
                    [sys.executable, str(cursorctl), "apply", theme, size],
                    capture_output=True, text=True, timeout=30, check=False,
                )
                result_code = result.returncode
                error_text = (result.stderr or result.stdout or "").strip()[:300]
            except (OSError, subprocess.TimeoutExpired) as exc:
                error_text = str(exc)[:300]
            GLib.idle_add(self._cursor_apply_finished, theme, result_code, error_text)

        threading.Thread(target=worker, daemon=True, name="VeyraCursorApply").start()
        return False

    def _stop_cursor_shake_monitor(self):
        """Stop the pointer watcher; its finally block restores the normal size."""
        process = getattr(self, "cursor_shake_process", None)
        self.cursor_shake_process = None
        if process is None or process.poll() is not None:
            return
        try:
            process.terminate()
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        except OSError:
            pass

    def _sync_cursor_shake_monitor(self, theme):
        """Start shake-to-locate only for Veyra Xcursor themes in an X11 session."""
        self._stop_cursor_shake_monitor()
        if not self.settings.get("cursor_shake_to_locate", True):
            return
        if theme not in ("Veyra-Obsidian", "Veyra-Pearl"):
            return
        session_type = str(os.environ.get("XDG_SESSION_TYPE", "x11")).lower()
        if session_type != "x11" or not os.environ.get("DISPLAY"):
            return
        helper = DATA_DIR / "cursorfx.py"
        if not helper.is_file():
            print("Veyra: brakuje cursorfx.py; efekt potrząśnięcia kursorem jest wyłączony.", file=sys.stderr)
            return
        try:
            base_size = max(18, min(48, int(self.settings.get("cursor_size", 24))))
            magnified_size = min(64, max(base_size + 10, round(base_size * 1.8)))
            log_dir = Path.home() / ".cache" / "veyra-shell"
            log_dir.mkdir(parents=True, exist_ok=True)
            with (log_dir / "cursorfx.log").open("a", encoding="utf-8") as log_stream:
                self.cursor_shake_process = subprocess.Popen(
                    [sys.executable, str(helper), "shake", "--base-size", str(base_size),
                     "--magnified-size", str(magnified_size)],
                    stdin=subprocess.DEVNULL, stdout=log_stream, stderr=subprocess.STDOUT,
                    close_fds=True,
                )
        except (OSError, TypeError, ValueError) as exc:
            self.cursor_shake_process = None
            print(f"Veyra: nie udało się uruchomić powiększania kursora: {exc}", file=sys.stderr)

    def _cursor_apply_finished(self, theme, result_code, error_text=""):
        self._cursor_apply_running = False
        if self._cursor_apply_pending and not getattr(self, "_shutdown_started", False):
            self._cursor_apply_pending = False
            self._apply_cursor_settings_async()
            return False
        if result_code != 0 and not getattr(self, "_shutdown_started", False):
            self._stop_cursor_shake_monitor()
            print(f"Veyra: nie udało się zastosować kursora {theme}: {error_text or 'błąd helpera'}", file=sys.stderr)
        elif not getattr(self, "_shutdown_started", False):
            self._sync_cursor_shake_monitor(theme)
        return False

    def reload_settings(self):
        loaded = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        if isinstance(loaded, dict):
            self.settings = {**DEFAULT_SETTINGS, **loaded}
        self.settings["pointer_trail"] = False
        save_json(SETTINGS_FILE, self.settings)
        self.theme = detect_theme(self.settings)
        self._theme_choice = self.settings.get("theme", "system")
        add_css(self.theme, self.settings)
        wanted_interval = 12000 if self.settings.get("low_memory_mode", False) else 8000
        if wanted_interval != self.ui_refresh_interval:
            if self.ui_refresh_source:
                remove_glib_source(self.ui_refresh_source)
            self.ui_refresh_interval = wanted_interval
            self.ui_refresh_source = GLib.timeout_add(self.ui_refresh_interval, self.refresh_ui)
        apply_panel_appearance(self.settings, self._rainbow_hue)
        self._sync_rainbow_animation()
        self.apply_icon_theme()
        self.apply_panel_scale()
        self._apply_cursor_settings_async()
        self.topbar._apply_weather_mode()
        self.dock._apply_music_visibility()
        self.dock._tick_music()
        self.dock.clock.set_visible(bool(self.settings.get("show_clock", True)))
        self.dock.workspace_switcher.set_visible(bool(self.settings.get("show_workspace_switcher", True)))
        self._sync_wallpaper_cycle()
        if self.settings.get("dock_auto_hide", True):
            self.dock._schedule_hide()
        else:
            self.dock.show_dock()
        self._sync_weather_timer()
        if self.pointer_fx is not None:
            self.pointer_fx.destroy()
            self.pointer_fx = None
        self.notify("Zastosowano ustawienia Veyra.")

    def _sync_wallpaper_cycle(self):
        """Cycle wallpaper frames using xfconf, never a fullscreen input overlay."""
        mode = str(self.settings.get("wallpaper_mode", "static"))
        playlist = [str(x) for x in self.settings.get("wallpaper_playlist", []) if isinstance(x, str) and Path(x).is_file()]
        enabled = bool(self.settings.get("wallpaper_enabled", True)) and mode in ("ambient", "video") and len(playlist) > 1
        interval = max(2, min(20, int(self.settings.get("wallpaper_video_interval_seconds", 8)))) if mode == "video" else max(120, int(self.settings.get("wallpaper_interval_seconds", 720)))
        if enabled and (self.wallpaper_source is None or getattr(self, "_wallpaper_timer_interval", None) != interval):
            if self.wallpaper_source is not None:
                remove_glib_source(self.wallpaper_source)
            self._wallpaper_timer_interval = interval
            self.wallpaper_source = GLib.timeout_add_seconds(interval, self._wallpaper_cycle_tick)
        elif not enabled and self.wallpaper_source is not None:
            remove_glib_source(self.wallpaper_source)
            self.wallpaper_source = None
            self._wallpaper_timer_interval = None

    def _wallpaper_cycle_tick(self):
        mode = str(self.settings.get("wallpaper_mode", "static"))
        playlist = [str(x) for x in self.settings.get("wallpaper_playlist", []) if isinstance(x, str) and Path(x).is_file()]
        if not self.settings.get("wallpaper_enabled", True) or mode not in ("ambient", "video") or len(playlist) < 2:
            self.wallpaper_source = None
            return False
        if getattr(self, "_fullscreen_suppressed", False):
            # Ambient/video wallpaper updates can trigger compositor uploads and
            # frame pacing spikes. Keep the playlist timer but pause its work
            # until the fullscreen application exits.
            return True
        if self._wallpaper_fetching or getattr(self, "_shutdown_started", False):
            return True
        self._wallpaper_fetching = True
        index = (int(self.settings.get("wallpaper_index", 0)) + 1) % len(playlist)
        target = playlist[index]
        helper = DATA_DIR / "wallpaperctl.py"
        def worker():
            try:
                result = subprocess.run([sys.executable, str(helper), "apply", target, "--no-reload"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        timeout=10, check=False)
                success = result.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                success = False
            GLib.idle_add(self._wallpaper_cycle_done, success, index, target)
        threading.Thread(target=worker, daemon=True, name="VeyraWallpaperCycle").start()
        return True

    def _wallpaper_cycle_done(self, success, index, target):
        self._wallpaper_fetching = False
        if success and not getattr(self, "_shutdown_started", False):
            self.settings["wallpaper_index"] = index
            self.settings["wallpaper_file"] = target
            save_json(SETTINGS_FILE, self.settings)
        return False

    def _sync_weather_timer(self):
        """Start/stop the optional weather refresh timer without leaking GLib sources."""
        enabled = bool(self.settings.get("weather_enabled", False))
        if enabled and self.weather_source is None:
            self.refresh_weather(force=True)
            self.weather_source = GLib.timeout_add_seconds(1800, self._weather_timer_tick)
        elif not enabled and self.weather_source is not None:
            try:
                remove_glib_source(self.weather_source)
            except Exception:
                pass
            self.weather_source = None

    def _weather_timer_tick(self):
        if not self.settings.get("weather_enabled", False):
            self.weather_source = None
            return False
        self.refresh_weather(force=True)
        return True

    def refresh_weather(self, force=False):
        """Fetch weather using cached IP geolocation with three-provider fallback.

        IP geolocation is approximate, not GPS. Coordinates are refreshed weekly;
        forecast requests remain off the GTK main thread.
        """
        if not self.settings.get("weather_enabled", False) or self._weather_fetching:
            return False
        now = int(time.time())
        if not force and now - int(self.settings.get("weather_updated", 0) or 0) < 1500:
            return False
        self._weather_fetching = True

        def read_json(url: str, user_agent: str) -> dict[str, Any]:
            request = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=9) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                payload = response.read(64 * 1024).decode("utf-8", "replace")
            value = json.loads(payload)
            if not isinstance(value, dict):
                raise RuntimeError("Nieprawidłowa odpowiedź serwera")
            return value

        def worker():
            result_data = None
            error_text = ""
            try:
                latitude = self.settings.get("weather_latitude")
                longitude = self.settings.get("weather_longitude")
                location = str(self.settings.get("weather_location", "") or "").strip()
                geo_provider = str(self.settings.get("weather_geo_provider", "cache") or "cache")
                geo_ip = str(self.settings.get("weather_ip", "") or "")
                try:
                    latitude = float(latitude) if latitude is not None else None
                    longitude = float(longitude) if longitude is not None else None
                    if latitude is not None and not -90 <= latitude <= 90:
                        raise ValueError("latitude out of range")
                    if longitude is not None and not -180 <= longitude <= 180:
                        raise ValueError("longitude out of range")
                except (TypeError, ValueError):
                    latitude = longitude = None

                geo_checked = int(self.settings.get("weather_geo_updated", 0) or 0)
                geo_stale = not geo_checked or now - geo_checked > 7 * 86400
                if latitude is None or longitude is None or (geo_stale and geo_provider != "manual"):
                    providers = (
                        ("ipapi", "https://ipapi.co/json/"),
                        ("ipwho", "https://ipwho.is/"),
                        ("ipinfo", "https://ipinfo.io/json"),
                    )
                    geo_data = None
                    provider_errors = []
                    for provider_name, geo_url in providers:
                        try:
                            raw_geo = read_json(geo_url, f"VeyraShell/{VERSION} weather-location")
                            geo_data = parse_geolocation_payload(provider_name, raw_geo)
                            if geo_data:
                                break
                            provider_errors.append(f"{provider_name}: nieprawidłowe dane")
                        except Exception as geo_exc:
                            provider_errors.append(f"{provider_name}: {str(geo_exc)[:60]}")
                    if not geo_data:
                        raise RuntimeError("Nie udało się ustalić lokalizacji IP. " + "; ".join(provider_errors))
                    latitude = float(geo_data["latitude"])
                    longitude = float(geo_data["longitude"])
                    location = str(geo_data.get("location") or "Przybliżona lokalizacja")
                    geo_provider = str(geo_data.get("provider") or "IP")
                    geo_ip = str(geo_data.get("ip") or "")

                params = urlencode({
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": "temperature_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m",
                    "timezone": "auto",
                    "temperature_unit": "celsius",
                    "wind_speed_unit": "kmh",
                })
                forecast = read_json(f"https://api.open-meteo.com/v1/forecast?{params}", f"VeyraShell/{VERSION} weather")
                current = forecast.get("current")
                if not isinstance(current, dict) or "temperature_2m" not in current:
                    raise RuntimeError("Serwis pogodowy nie zwrócił aktualnych warunków")
                code = int(current.get("weather_code", 0))
                is_day = bool(int(current.get("is_day", 1)))
                description, icon_key = weather_condition(code, is_day)
                result_data = {
                    "latitude": latitude, "longitude": longitude, "location": location,
                    "geo_provider": geo_provider, "ip": geo_ip,
                    "description": description, "weather_icon": icon_key,
                    "temperature": round(float(current["temperature_2m"])),
                    "feels_like": round(float(current.get("apparent_temperature", current["temperature_2m"]))),
                    "precipitation": float(current.get("precipitation", 0.0)),
                    "wind_speed": round(float(current.get("wind_speed_10m", 0.0))),
                }
            except Exception as exc:
                error_text = str(exc) or exc.__class__.__name__
            GLib.idle_add(self._weather_result, result_data, error_text)

        threading.Thread(target=worker, daemon=True, name="VeyraWeatherFetch").start()
        return False

    def _weather_result(self, data, error_text=""):
        self._weather_fetching = False
        if not self.settings.get("weather_enabled", False):
            return False
        if not data:
            message = (error_text or "brak połączenia").replace("\n", " ")[:100]
            self.settings["weather_error"] = message
            self.topbar.set_weather_display("cloud", "—°", f"Nie udało się pobrać pogody: {message}. Kliknij, aby ponowić próbę.")
            save_json(SETTINGS_FILE, self.settings)
            return False

        location = str(data.get("location", "Twoja okolica")).strip() or "Twoja okolica"
        description = str(data.get("description", "Warunki zmienne"))
        icon_key = str(data.get("weather_icon", "partly"))
        temperature = int(data.get("temperature", 0))
        feels_like = int(data.get("feels_like", temperature))
        wind_speed = int(data.get("wind_speed", 0))
        precipitation = float(data.get("precipitation", 0.0))
        tooltip = (
            f"{description} · odczuwalna {feels_like}°C · wiatr {wind_speed} km/h · "
            f"opad {precipitation:g} mm · {location} (lokalizacja przybliżona z IP)"
        )
        self.topbar.set_weather_display(icon_key, f"{temperature}°", tooltip)
        self.settings.update({
            "weather_location": location, "weather_latitude": float(data["latitude"]),
            "weather_longitude": float(data["longitude"]),
            "weather_text": f"{temperature}°C · {description}",
            "weather_updated": int(time.time()), "weather_error": "",
            "weather_geo_provider": str(data.get("geo_provider") or "cache"),
            "weather_geo_updated": int(time.time()) if data.get("geo_provider") not in (None, "cache", "manual") else int(self.settings.get("weather_geo_updated", 0) or time.time()),
            "weather_ip": str(data.get("ip") or self.settings.get("weather_ip", "")),
        })
        save_json(SETTINGS_FILE, self.settings)
        return False

    def close_control_socket(self):
        if getattr(self, "_sources_closed", False):
            return
        self._sources_closed = True
        launch_feedback = getattr(self, "launch_feedback", None)
        if launch_feedback is not None:
            launch_feedback.stop()
        topbar = getattr(self, "topbar", None)
        weather_float = getattr(topbar, "weather_float_window", None) if topbar is not None else None
        if weather_float is not None:
            try:
                weather_float.destroy()
            except Exception:
                pass
        for window_name in ("transition", "overview", "window_switcher", "minimize_overlay", "launcher_overlay", "topbar", "dock"):
            window = getattr(self, window_name, None)
            if window is None:
                continue
            for source_attr in ("frame_source", "commit_timer", "hide_timer", "_marker_refresh_source", "_animation_source", "_music_source", "_music_progress_source", "clock_source", "_refresh_source", "_active_process_source", "_task_poll_source"):
                source_id = getattr(window, source_attr, None)
                if source_id:
                    remove_glib_source(source_id)
                    setattr(window, source_attr, None)
            if hasattr(window, "animating"):
                window.animating = False
        switcher = getattr(getattr(self, "dock", None), "workspace_switcher", None)
        if switcher is not None and getattr(switcher, "_refresh_source", None):
            remove_glib_source(switcher._refresh_source)
            switcher._refresh_source = None
        for icon in getattr(getattr(self, "dock", None), "icons", []):
            for source_attr in ("_animation_source", "_minimize_pulse_source", "_launch_pulse_source"):
                source_id = getattr(icon, source_attr, None)
                if source_id:
                    remove_glib_source(source_id)
                    setattr(icon, source_attr, None)
        for source_attr in ("_fullscreen_watch_source", "_fullscreen_event_source", "edge_watch_source", "ui_refresh_source", "weather_source", "wallpaper_source", "rainbow_source", "_workspace_change_source", "startup_hide_source"):
            source_id = getattr(self, source_attr, None)
            if source_id:
                remove_glib_source(source_id)
                setattr(self, source_attr, None)
        if self.pointer_fx is not None:
            try:
                self.pointer_fx.destroy()
            except Exception:
                pass
            self.pointer_fx = None
        if self.control_poll:
            try:
                remove_glib_source(self.control_poll)
            except Exception:
                pass
        if self.control_sock:
            self.control_sock.close()
            self.control_sock = None
        try:
            CONTROL_SOCKET.unlink(missing_ok=True)
        except Exception:
            pass

    def show_launcher(self):
        if self._fullscreen_suppressed:
            return
        self.topbar.show_all()
        self.topbar.present()
        self.dock.show_dock()
        self.launcher_overlay.show_launcher()

    def on_dock_scroll(self, widget, event):
        return self.dock._scroll_event(widget, event)

    def apply_panel_scale(self):
        if hasattr(self, "topbar"):
            self.topbar.apply_scale()
        if hasattr(self, "dock"):
            self.dock.apply_scale()

    def refresh_monitor(self):
        # Gdk.Display/Gdk.Monitor replaced the deprecated Gdk.Screen monitor APIs.
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() if display is not None else None
        if monitor is not None:
            self.monitor = monitor.get_geometry()
            return
        screen = Gdk.Screen.get_default()
        if screen is None:
            raise RuntimeError("Nie można odczytać geometrii ekranu X11.")
        self.monitor = screen.get_monitor_geometry(0)

    def _workspace_index(self) -> int:
        workspaces = self.wnck_screen.get_workspaces() or []
        active = self.wnck_screen.get_active_workspace()
        try:
            return workspaces.index(active)
        except ValueError:
            return 0

    def _workspace_changed(self, *_args):
        # Never enumerate Wnck workspaces/windows while libwnck is dispatching
        # its workspace signal. Defer the whole transition until the signal ends.
        if self._workspace_change_source is None:
            self._workspace_change_source = GLib.idle_add(self._process_workspace_changed)
        return False

    def _process_workspace_changed(self):
        self._workspace_change_source = None
        index = self._workspace_index()
        previous_index = self.last_workspace
        direction = 1 if index >= previous_index else -1
        self.last_workspace = index
        if index == previous_index:
            return False
        spaces = self.wnck_screen.get_workspaces() or []
        name = spaces[index].get_name() if index < len(spaces) else f"Pulpit {index + 1}"
        overview = getattr(self, "overview", None)
        if overview is not None and overview.get_visible():
            GLib.timeout_add(120, overview._refresh_workspace_view)
        else:
            self.transition.play(index, direction, name)
        GLib.idle_add(self._refresh_ws)
        GLib.timeout_add(90, self.topbar.refresh)
        GLib.timeout_add(120, self.dock.update_active_markers)
        return False

    def _refresh_ws(self):
        self.dock.workspace_switcher.refresh()
        return False

    def restore_window(self, win, activate=True):
        """Restore a minimized libwnck window using its required X11 timestamp."""
        try:
            timestamp = wnck_timestamp()
            if win.is_minimized():
                win.unminimize(timestamp)
            if activate:
                win.activate(timestamp)
            return True
        except Exception as exc:
            self.notify(f"Nie udało się przywrócić okna: {exc}")
            return False

    def activate_window(self, win):
        return self.restore_window(win, activate=True)

    def set_minimize_icon_geometry(self, win, target=None):
        """Set the EWMH/libwnck icon target to the matching dock icon when available."""
        try:
            if target is None:
                for icon in getattr(self.dock, "icons", []):
                    if self.windows_for(icon.item, [win]):
                        target = icon
                        break
            if target is None or not target.get_realized():
                return False
            top = target.get_toplevel()
            top_window = top.get_window()
            if top_window is None:
                return False
            origin = top_window.get_origin()
            if isinstance(origin, tuple) and len(origin) >= 3:
                _ok, root_x, root_y = origin[0], int(origin[1]), int(origin[2])
            else:
                return False
            translated = target.translate_coordinates(top, 0, 0)
            if not translated or len(translated) < 3 or not translated[0]:
                return False
            local_x, local_y = int(translated[1]), int(translated[2])
            allocation = target.get_allocation()
            x = root_x + local_x
            y = root_y + local_y
            win.set_icon_geometry(x, y, max(1, int(allocation.width)), max(1, int(allocation.height)))
            return True
        except Exception as exc:
            print(f"Veyra: nie udało się ustawić celu animacji docka: {exc}", file=sys.stderr)
            return False

    def minimize_window(self, win):
        try:
            self.minimize_overlay.play(win)
        except Exception:
            try:
                win.minimize()
            except Exception:
                pass

    def minimize_windows(self, windows):
        for index, win in enumerate(list(windows)):
            GLib.timeout_add(index * 310, lambda w=win: (self.minimize_window(w), False)[1])

    def available_apps(self):
        try:
            infos = [info for info in Gio.AppInfo.get_all() if info.get_id() and info.should_show()]
        except Exception:
            infos = []
        unique = {info.get_id(): info for info in infos}
        return sorted(unique.values(), key=lambda info: (info.get_name() or "").casefold())

    def pin_app_info(self, info):
        desktop_id = info.get_id() or ""
        if not desktop_id:
            self.notify("Ta aplikacja nie udostępnia identyfikatora .desktop.")
            return
        launch_id = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
        name = info.get_name() or launch_id
        executable = info.get_executable() or ""
        match_terms = [name.lower()]
        if executable:
            match_terms.append(Path(executable.split()[0]).name.lower())
        icon_name = "application-x-executable"
        try:
            icon = info.get_icon()
            if isinstance(icon, Gio.ThemedIcon):
                names = icon.get_names()
                if names:
                    icon_name = names[0]
            elif icon:
                icon_name = icon.to_string() or icon_name
        except Exception:
            pass
        item = {
            "name": name,
            "icon": icon_name,
            "command": ["gtk-launch", launch_id],
            "match": list(dict.fromkeys(match_terms)),
            "desktop_id": desktop_id,
        }
        if any(existing.get("desktop_id") == desktop_id or existing.get("command") == item["command"] for existing in self.launchers):
            self.notify(f"{name} jest już przypięta do Docka.")
            return
        self.launchers.append(item)
        save_json(LAUNCHERS_FILE, self.launchers)
        self.rebuild_icons()
        self.notify(f"Przypięto {name} do Docka.")

    def pin_window(self, win):
        app = None
        try:
            app = win.get_application()
        except Exception:
            pass
        app_name = app.get_name() if app else ""
        group_name = win.get_class_group_name() or ""
        hay = " ".join((app_name, group_name, win.get_name() or "")).casefold()
        best = None
        best_score = 0
        for info in self.available_apps():
            name = (info.get_name() or "").casefold()
            exe = (info.get_executable() or "").casefold()
            desktop = (info.get_id() or "").casefold()
            score = 0
            if name and name == app_name.casefold():
                score = 100
            elif name and name in hay:
                score = 80
            elif exe and Path(exe.split()[0]).name in hay:
                score = 70
            elif desktop and any(part and part in hay for part in desktop.replace(".desktop", "").split(".")):
                score = 20
            if score > best_score:
                best, best_score = info, score
        if best:
            self.pin_app_info(best)
        else:
            self.notify("Nie znalazłem pliku .desktop tej aplikacji. Otwórz bibliotekę aplikacji przyciskiem z logo Veyra i przypnij ją z menu prawego przycisku.")

    def windows_for(self, item, windows=None):
        terms = [str(x).lower() for x in item.get("match", [])]
        if not terms:
            return []
        found = []
        for win in windows if windows is not None else (self.wnck_screen.get_windows() or []):
            try:
                if win.is_skip_tasklist():
                    continue
                haystack = " ".join((str(win.get_name() or ""), str(win.get_class_group_name() or ""), str(win.get_application().get_name() if win.get_application() else ""))).lower()
                if any(term in haystack for term in terms):
                    found.append(win)
            except Exception:
                continue
        return found

    def launch(self, item):
        command = item.get("command", [])
        if isinstance(command, str):
            command = [command]
        if not command:
            return
        try:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.launch_feedback.play(item)
        except FileNotFoundError:
            self.notify(f"Nie znaleziono polecenia: {command[0]}")
        except Exception as exc:
            self.notify(f"Nie można uruchomić aplikacji: {exc}")

    def activate_or_launch(self, item):
        windows = self.windows_for(item)
        if windows:
            active = self.wnck_screen.get_active_window()
            target = next((w for w in windows if w == active), windows[0])
            if target == active:
                self.minimize_window(target)
            else:
                self.activate_window(target)
            return
        self.launch(item)

    @staticmethod
    def launcher_key(item):
        desktop_id = str(item.get("desktop_id") or "")
        command = item.get("command", [])
        if isinstance(command, str):
            command = [command]
        return desktop_id or json.dumps(command, ensure_ascii=False, separators=(",", ":"))

    def handle_drag_drop(self, source, destination, after=False):
        if source.startswith("dock:") and destination.startswith("dock:"):
            return self.reorder_launcher(source[5:], destination[5:], after=after)
        return False

    def reorder_launcher(self, source_key, destination_key, after=False):
        if source_key == destination_key:
            return False
        current = list(self.launchers)
        source_index = next((i for i, item in enumerate(current) if self.launcher_key(item) == source_key), None)
        destination_index = next((i for i, item in enumerate(current) if self.launcher_key(item) == destination_key), None)
        if source_index is None or destination_index is None:
            return False
        moving = current.pop(source_index)
        destination_index = next((i for i, item in enumerate(current) if self.launcher_key(item) == destination_key), len(current))
        if after:
            destination_index += 1
        current.insert(max(0, min(destination_index, len(current))), moving)
        self.launchers = current
        save_json(LAUNCHERS_FILE, self.launchers)
        self.rebuild_icons()
        return True

    def move_launcher(self, item, direction: int):
        try:
            index = next(i for i, current in enumerate(self.launchers) if current == item)
        except StopIteration:
            return False
        target = index + (-1 if direction < 0 else 1)
        if not 0 <= target < len(self.launchers):
            return False
        self.launchers[index], self.launchers[target] = self.launchers[target], self.launchers[index]
        save_json(LAUNCHERS_FILE, self.launchers)
        self.rebuild_icons()
        return True

    def remove_launcher(self, item):
        name = str(item.get("name") or "aplikację")
        if not confirm_action(self.dock, "Usunąć aplikację z Docka?", f"Czy na pewno chcesz usunąć „{name}” z dolnego paska?", "Usuń z Docka"):
            return False
        self.launchers = [entry for entry in self.launchers if entry != item]
        save_json(LAUNCHERS_FILE, self.launchers)
        self.rebuild_icons()
        return True

    def show_network_info(self, *_args):
        """Show actual local interface addresses and asynchronously resolve the public IP."""
        dialog = _new_modal_dialog("Sieć · adresy IP", self.dock)
        dialog.add_button("Zamknij", Gtk.ResponseType.CLOSE)
        dialog.set_default_size(520, 360)
        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_margin_top(14)
        content.set_margin_bottom(14)
        content.set_margin_start(16)
        content.set_margin_end(16)
        heading = Gtk.Label(label="Połączenie sieciowe", xalign=0)
        heading.get_style_context().add_class("popover-title")
        content.pack_start(heading, False, False, 0)
        local_label = Gtk.Label(label="Odczytuję interfejsy sieciowe…", xalign=0)
        local_label.set_selectable(True)
        local_label.set_line_wrap(True)
        content.pack_start(local_label, False, False, 0)
        gateway_label = Gtk.Label(label="Brama domyślna: —", xalign=0)
        gateway_label.set_selectable(True)
        content.pack_start(gateway_label, False, False, 0)
        public_label = Gtk.Label(label="Publiczny adres IP: sprawdzanie…", xalign=0)
        public_label.set_selectable(True)
        content.pack_start(public_label, False, False, 0)
        provider_label = Gtk.Label(label="Adres publiczny jest pobierany z zewnętrznego serwisu; lokalne adresy są odczytywane z systemu.", xalign=0, wrap=True)
        provider_label.get_style_context().add_class("popover-subtitle")
        content.pack_start(provider_label, False, False, 0)

        local_data = {"text": "", "copy": ""}
        addr4 = run(["ip", "-j", "address", "show", "up"], timeout=2.5)
        route4 = run(["ip", "-j", "route", "show", "default"], timeout=2.5)
        route6 = run(["ip", "-6", "-j", "route", "show", "default"], timeout=2.5)
        normalized = parse_ip_command_output(
            addr4.stdout if addr4 and addr4.returncode == 0 else "[]",
            route4.stdout if route4 and route4.returncode == 0 else "[]",
            route6.stdout if route6 and route6.returncode == 0 else "[]",
        )
        lines = []
        copy_lines = []
        for iface in normalized["interfaces"]:
            lines.append(f"{iface['name']} ({iface['state']}):")
            for address in iface["addresses"]:
                lines.append(f"  {address}")
                copy_lines.append(address)
        if not lines:
            lines.append("Nie znaleziono aktywnych adresów IPv4/IPv6. Sprawdź polecenie `ip` i stan interfejsu.")
        local_data["text"] = "\n".join(lines)
        local_data["copy"] = "\n".join(copy_lines)
        local_label.set_text(local_data["text"])
        gateways = normalized["gateways"]
        gateway_text = " · ".join(f"{item['family']}: {item['gateway']} przez {item['interface']}" for item in gateways) or "Brak domyślnej bramy"
        gateway_label.set_text("Brama domyślna: " + gateway_text)
        copy_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        copy_local = Gtk.Button(label="Kopiuj lokalne IP")
        copy_local.set_sensitive(bool(local_data["copy"]))
        copy_local.connect("clicked", lambda *_: self._copy_to_clipboard(local_data["copy"]))
        copy_public = Gtk.Button(label="Kopiuj publiczne IP")
        copy_public.set_sensitive(False)
        copy_row.pack_start(copy_local, False, False, 0)
        copy_row.pack_start(copy_public, False, False, 0)
        content.pack_start(copy_row, False, False, 4)

        def public_worker():
            found = None
            errors = []
            endpoints = (
                ("https://api.ipify.org?format=json", "json"),
                ("https://ifconfig.co/json", "json"),
                ("https://api64.ipify.org", "text"),
            )
            for url, mode in endpoints:
                try:
                    request = urllib.request.Request(url, headers={"User-Agent": f"VeyraShell/{VERSION}", "Accept": "application/json,text/plain"})
                    with urllib.request.urlopen(request, timeout=4.5) as response:
                        if response.status != 200:
                            raise RuntimeError(f"HTTP {response.status}")
                        body = response.read(4096).decode("utf-8", "replace").strip()
                    if mode == "json":
                        payload = json.loads(body)
                        raw_ip = payload.get("ip", "") if isinstance(payload, dict) else ""
                    else:
                        raw_ip = body
                    found = valid_ip_address(str(raw_ip), public=True)
                    if found:
                        break
                    errors.append("Nieprawidłowy adres IP")
                except Exception as exc:
                    errors.append(str(exc)[:65])
            GLib.idle_add(public_done, found, errors)

        def public_done(found, errors):
            if not dialog.get_visible():
                return False
            if found:
                public_label.set_text("Publiczny adres IP: " + found)
                provider_label.set_text("Adres publiczny potwierdzony przez serwis zewnętrzny. Lokalizacja IP pozostaje przybliżona.")
                copy_public.set_sensitive(True)
                copy_public.connect("clicked", lambda *_: self._copy_to_clipboard(found))
            else:
                public_label.set_text("Publiczny adres IP: niedostępny")
                provider_label.set_text("Nie udało się pobrać publicznego IP. " + "; ".join(errors[:3]))
            return False

        threading.Thread(target=public_worker, daemon=True, name="VeyraPublicIP").start()
        dialog.show_all()
        dialog.run()
        dialog.destroy()
        return False

    @staticmethod
    def _copy_to_clipboard(text):
        try:
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(str(text), -1)
            clipboard.store()
        except Exception:
            pass

    def notify(self, message):
        run(["notify-send", APP_NAME, message])
        print(message, file=sys.stderr)

    def audio_volume(self, kind: str) -> float:
        entity = "@DEFAULT_SINK@" if kind == "sink" else "@DEFAULT_SOURCE@"
        command = ["pactl", "get-sink-volume" if kind == "sink" else "get-source-volume", entity]
        result = run(command)
        match = re.search(r"(\d+)%", result.stdout) if result else None
        return float(match.group(1)) if match else 50.0

    def queue_audio_change(self, kind: str, value: int):
        if kind in self.audio_pending:
            remove_glib_source(self.audio_pending[kind])
        self.audio_pending[kind] = GLib.timeout_add(100, self._apply_audio, kind, value)

    def _apply_audio(self, kind: str, value: int):
        self.audio_pending.pop(kind, None)
        if kind == "sink":
            run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{value}%"])
        else:
            run(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", f"{value}%"])
        return False

    def show_power_menu(self, widget=None):
        menu = Gtk.Menu()
        actions = [
            ("system-lock-screen-symbolic", "Zablokuj ekran", ["xflock4"]),
            ("media-playback-pause-symbolic", "Uśpij komputer", ["systemctl", "suspend"]),
            ("system-log-out-symbolic", "Wyloguj z Veyra Desktop…" if self.desktop_session_mode else "Wyloguj z Veyra…", ["xfce4-session-logout", "--logout"]),
            ("system-reboot-symbolic", "Uruchom ponownie…", ["xfce4-session-logout", "--reboot"]),
            ("system-shutdown-symbolic", "Wyłącz komputer…", ["xfce4-session-logout", "--halt"]),
        ]
        for index, (icon_name, label, command) in enumerate(actions):
            if index in (1, 2):
                menu.append(Gtk.SeparatorMenuItem())
            item = Gtk.ImageMenuItem.new_with_label(label)
            image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
            item.set_image(image)
            item.set_always_show_image(True)
            item.connect("activate", lambda *_a, cmd=command: self._run_session_action(cmd))
            menu.append(item)
        menu.show_all()
        if widget is not None:
            menu_popup(menu, widget)
        else:
            menu.popup_at_pointer(None)

    def _run_session_action(self, command):
        if command and command[0] == "xflock4":
            if not launch_detached(command):
                launch_detached(["loginctl", "lock-session"])
            return
        if command and command[0] == "systemctl":
            dialog = Gtk.MessageDialog(transient_for=self.topbar, modal=True, message_type=Gtk.MessageType.QUESTION,
                                       buttons=Gtk.ButtonsType.CANCEL, text="Uśpić komputer?")
            dialog.add_button("Uśpij", Gtk.ResponseType.OK)
            response = dialog.run(); dialog.destroy()
            if response != Gtk.ResponseType.OK:
                return
        launch_detached(command)

    def open_sound_settings(self):
        if not launch_detached(["pavucontrol"]):
            launch_detached(["xfce4-settings-manager"])

    def _set_update_indicator(self, available: bool, version: str = ""):
        button = getattr(self.topbar, "update_button", None)
        if button is None:
            return
        context = button.get_style_context()
        label = getattr(self.topbar, "update_label", None)
        if available:
            context.add_class("update-available")
            if label is not None:
                label.set_text("Aktualizuj")
                label.show()
            button.set_tooltip_text(
                f"Dostępna aktualizacja Veyra {version} · kliknij, aby zaktualizować całe środowisko"
            )
        else:
            context.remove_class("update-available")
            if label is not None:
                label.hide()
            button.set_tooltip_text("Veyra Update Center · sprawdź wydania GitHub")

    def _startup_update_check(self):
        repo = str(self.settings.get("update_repo", "") or "").strip()
        last = int(self.settings.get("update_last_check", 0) or 0)
        if repo and self.settings.get("update_auto_check", True) and time.time() - last >= 180:
            self._check_updates_async(repo, automatic=True)
        return False

    def _periodic_update_check(self):
        repo = str(self.settings.get("update_repo", "") or "").strip()
        if repo and self.settings.get("update_auto_check", True):
            self._check_updates_async(repo, automatic=True)
        return True

    def _check_updates_async(self, repo: str, automatic: bool = False, callback=None, include_history: bool = False):
        request = (str(repo), bool(automatic), callback, bool(include_history))
        if self._update_checking:
            # A manual click made while the background check is running must wait
            # for it and then fetch the full catalog, not fail with a fake error.
            if callback is not None or not automatic:
                queue = getattr(self, "_update_check_queue", None)
                if queue is None:
                    queue = self._update_check_queue = []
                if not any(item[0] == request[0] and item[2] is callback and item[3] == request[3] for item in queue):
                    queue.append(request)
            return
        self._update_checking = True

        def worker():
            try:
                result = check_release_catalog(repo, VERSION) if include_history else check_latest(repo, VERSION)
            except Exception as exc:
                result = {"error": str(exc)}
            GLib.idle_add(self._update_check_finished, result, automatic, callback)

        threading.Thread(target=worker, daemon=True, name="VeyraUpdateCheck").start()

    def _update_check_finished(self, result, automatic=False, callback=None):
        self._update_checking = False
        now = int(time.time())
        if result.get("error"):
            self.settings["update_last_error"] = str(result["error"])[:500]
            self.settings["update_last_attempt"] = now
            if not automatic:
                self.notify("Nie udało się odświeżyć aktualizacji. Sprawdź połączenie z GitHubem; poprzednie dane pozostają zachowane.")
        else:
            self._update_info = result
            available = bool(result.get("update_available"))
            tag = str(result.get("latest_version") or "")
            self.settings["update_cache"] = result
            self.settings["update_catalog_cache"] = result
            self.settings["update_last_check"] = now
            self.settings["update_last_attempt"] = now
            self.settings["update_last_error"] = ""
            self.settings["update_available_version"] = tag if available else ""
            self._set_update_indicator(available, tag)
            if available:
                if automatic and self.settings.get("update_later_version") != tag:
                    notified = str(self.settings.get("update_notified_version") or "")
                    if notified != tag:
                        self.notify(f"Dostępna aktualizacja Veyra {tag}. Kliknij „Aktualizuj” na górnym pasku.")
                        self.settings["update_notified_version"] = tag
            else:
                self.settings["update_notified_version"] = ""
        save_json(SETTINGS_FILE, self.settings)
        if callback:
            try:
                callback(result)
            except Exception as exc:
                print(f"Veyra Update Center: callback error: {exc}", file=sys.stderr)
        queue = getattr(self, "_update_check_queue", [])
        if queue and not getattr(self, "_shutdown_started", False):
            next_request = queue.pop(0)
            GLib.idle_add(self._check_updates_async, *next_request)
        return False

    def _show_pending_update_confirmation(self):
        """Give the new shell 20 seconds to prove it started; otherwise watchdog restores it."""
        pending = read_pending_update()
        if not pending or getattr(self, "_shutdown_started", False):
            return False
        dialog = _new_modal_dialog("Veyra · Potwierdź aktualizację", self.topbar)
        dialog.set_default_size(470, 220)
        dialog.set_keep_above(True)
        dialog.set_deletable(False)
        area = dialog.get_content_area()
        area.set_spacing(12)
        area.set_margin_top(18); area.set_margin_bottom(16)
        area.set_margin_start(18); area.set_margin_end(18)

        title = Gtk.Label(label=f"Veyra {pending.get('version', '')} została uruchomiona", xalign=0)
        title.get_style_context().add_class("popover-title")
        area.pack_start(title, False, False, 0)
        description = Gtk.Label(
            label="Sprawdź, czy górny i dolny pasek, menu oraz pulpit działają poprawnie. "
                  "Masz 20 sekund na zachowanie aktualizacji. Jeśli nowa wersja się nie załaduje, "
                  "nie klikaj niczego — Veyra automatycznie przywróci poprzednią kopię.",
            xalign=0, wrap=True,
        )
        description.get_style_context().add_class("popover-subtitle")
        area.pack_start(description, False, False, 0)
        countdown = Gtk.Label(label="Pozostały czas: 20 s", xalign=0)
        countdown.get_style_context().add_class("popover-title")
        area.pack_start(countdown, False, False, 0)

        keep_button = dialog.add_button("Zachowaj aktualizację", Gtk.ResponseType.ACCEPT)
        restore_button = dialog.add_button("Przywróć kopię zapasową", Gtk.ResponseType.REJECT)
        keep_button.get_style_context().add_class("suggested-action")
        restore_button.get_style_context().add_class("destructive-action")
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        state = {"busy": False, "timer": None}

        def finish_rollback(result, error):
            state["busy"] = False
            if error:
                countdown.set_text("Nie udało się przywrócić kopii: " + str(error))
                keep_button.set_sensitive(False)
                restore_button.set_sensitive(False)
                return False
            dialog.destroy()
            self.notify(f"Przywrócono Veyra {result.get('restored_version', 'poprzednią wersję')}. Powłoka uruchomi się ponownie.")
            self._restart_after_update()
            return False

        def on_response(_dialog, response):
            if state["busy"]:
                return
            if response == Gtk.ResponseType.ACCEPT:
                if confirm_pending_update():
                    if state["timer"]:
                        remove_glib_source(state["timer"])
                    dialog.destroy()
                    self.notify(f"Zachowano aktualizację Veyra {pending.get('version', '')}.")
                else:
                    countdown.set_text("Nie znaleziono oczekującej aktualizacji. Sprawdzam stan kopii…")
                return
            if response == Gtk.ResponseType.REJECT:
                state["busy"] = True
                keep_button.set_sensitive(False)
                restore_button.set_sensitive(False)
                countdown.set_text("Przywracanie poprzedniej wersji…")

                def worker():
                    try:
                        result = rollback_pending_update(restart=False)
                        error = None
                    except Exception as exc:
                        result, error = None, str(exc)
                    GLib.idle_add(finish_rollback, result, error)

                threading.Thread(target=worker, daemon=True, name="VeyraUpdateRollback").start()

        def tick():
            current = read_pending_update()
            if current is None:
                # The independent watchdog is already restoring (or the user
                # confirmed the update in another UI event).
                return False
            remaining = max(0, int(float(current["deadline"]) - time.time() + 0.999))
            countdown.set_text(f"Pozostały czas: {remaining} s")
            if remaining <= 0:
                keep_button.set_sensitive(False)
                restore_button.set_sensitive(False)
                countdown.set_text("Czas minął. Automatycznie przywracam poprzednią wersję…")
                return False
            return True

        dialog.connect("response", on_response)
        dialog.connect("delete-event", lambda *_: True)
        dialog.show_all()
        state["timer"] = GLib.timeout_add(200, tick)
        tick()
        return False

    def _restart_after_update(self):
        """Exit the old GTK process and relaunch the freshly installed shell."""
        self.quit_and_restore_panels()
        command = 'sleep 1.2; exec "$HOME/.local/bin/veyra-shell"'
        try:
            subprocess.Popen(
                ["/bin/sh", "-c", command], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True, close_fds=True,
            )
        except OSError as exc:
            print(f"Veyra: aktualizacja jest zainstalowana, ale restart nie powiódł się: {exc}", file=sys.stderr)

    def show_update_center(self, _widget=None):
        dialog = _new_modal_dialog("Veyra Update Center", self.topbar)
        dialog.set_default_size(650, 650)
        later_button = dialog.add_button("Zamknij", Gtk.ResponseType.CLOSE)
        area = dialog.get_content_area()
        area.set_spacing(10)
        area.set_margin_top(16); area.set_margin_bottom(16); area.set_margin_start(18); area.set_margin_end(18)

        title = Gtk.Label(label="Veyra Update Center", xalign=0)
        title.get_style_context().add_class("popover-title")
        area.pack_start(title, False, False, 0)
        current = Gtk.Label(label=f"Zainstalowana wersja: {VERSION}", xalign=0)
        current.get_style_context().add_class("popover-subtitle")
        area.pack_start(current, False, False, 0)

        source_label = Gtk.Label(label="Automatyczne aktualizacje Veyra · sprawdzanie w tle co 3 minuty", xalign=0)
        source_label.get_style_context().add_class("popover-subtitle")
        area.pack_start(source_label, False, False, 0)

        last_check = int(self.settings.get("update_last_check", 0) or 0)
        last_check_text = time.strftime("%d.%m.%Y, %H:%M", time.localtime(last_check)) if last_check else "jeszcze nie sprawdzano"
        status = Gtk.Label(
            label=f"Ostatnie udane sprawdzenie: {last_check_text}. Odświeżam listę wydań…",
            xalign=0, wrap=True,
        )
        status.get_style_context().add_class("popover-subtitle")
        area.pack_start(status, False, False, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        check_button = Gtk.Button(label="Sprawdź aktualizacje")
        check_button.get_style_context().add_class("popover-action")
        update_now_button = Gtk.Button(label="Aktualizuj teraz")
        update_now_button.get_style_context().add_class("popover-action")
        update_now_button.set_sensitive(False)
        actions.pack_start(check_button, True, True, 0)
        actions.pack_start(update_now_button, True, True, 0)
        area.pack_start(actions, False, False, 0)

        history_heading = Gtk.Label(label="Historia wydań · rozwiń, aby zobaczyć szczegóły", xalign=0)
        history_heading.get_style_context().add_class("popover-title")
        area.pack_start(history_heading, False, False, 0)

        history_scroll = Gtk.ScrolledWindow()
        history_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        history_scroll.set_shadow_type(Gtk.ShadowType.IN)
        history_scroll.set_size_request(-1, 310)
        history_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        history_scroll.add(history_list)
        area.pack_start(history_scroll, True, True, 0)

        cached_catalog = self.settings.get("update_catalog_cache")
        if not isinstance(cached_catalog, dict):
            cached_catalog = self.settings.get("update_cache", {})
        info_box = {"info": cached_catalog if isinstance(cached_catalog, dict) else None,
                    "updating": False, "restart": False}
        dialog.connect("delete-event", lambda *_: bool(info_box["updating"]))

        def dialog_alive():
            try:
                return bool(dialog.get_visible())
            except RuntimeError:
                return False

        def clear_history():
            for widget in history_list.get_children():
                history_list.remove(widget)

        def render_history(releases, empty_text="Brak zapisanej historii wydań. Trwa pierwsze sprawdzanie GitHuba…"):
            clear_history()
            if not releases:
                empty = Gtk.Label(label=empty_text, xalign=0, wrap=True)
                empty.get_style_context().add_class("popover-subtitle")
                history_list.pack_start(empty, False, False, 6)
            for release in releases:
                version = str(release.get("latest_version") or "Nieznana wersja")
                name = str(release.get("release_name") or version)
                published = str(release.get("published_at") or "")
                published = published[:10] if published else "Data nieznana"
                if release.get("prerelease"):
                    state_label = " · WERSJA TESTOWA"
                elif release.get("update_available"):
                    state_label = " · DOSTĘPNA AKTUALIZACJA"
                elif version_key_safe(version) == version_key_safe(VERSION):
                    state_label = " · ZAINSTALOWANA"
                else:
                    state_label = " · HISTORIA"

                expander = Gtk.Expander()
                expander.set_expanded(False)
                summary = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                top_line = Gtk.Label(label=f"{version}{state_label}", xalign=0)
                top_line.get_style_context().add_class("popover-title")
                second_line = Gtk.Label(label=f"{name}  ·  {published}", xalign=0)
                second_line.get_style_context().add_class("popover-subtitle")
                summary.pack_start(top_line, False, False, 0)
                summary.pack_start(second_line, False, False, 0)
                expander.set_label_widget(summary)

                detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
                detail.set_margin_start(14); detail.set_margin_end(8)
                body = str(release.get("body") or "Brak opisu zmian dla tego wydania.")[:12000]
                changelog = Gtk.TextView()
                changelog.set_editable(False)
                changelog.set_cursor_visible(False)
                changelog.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
                changelog.set_left_margin(8); changelog.set_right_margin(8)
                changelog.set_top_margin(7); changelog.set_bottom_margin(7)
                changelog.get_buffer().set_text(body)
                changelog.set_size_request(-1, min(220, max(72, 22 * (body.count("\n") + 1))))
                detail_scroll = Gtk.ScrolledWindow()
                detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
                detail_scroll.set_shadow_type(Gtk.ShadowType.IN)
                detail_scroll.add(changelog)
                detail.pack_start(detail_scroll, False, False, 0)
                url = str(release.get("html_url") or "")
                if url.startswith("https://github.com/"):
                    link = Gtk.LinkButton.new_with_label(url, "Otwórz wydanie na GitHubie")
                    detail.pack_start(link, False, False, 0)
                expander.add(detail)
                history_list.pack_start(expander, False, False, 0)
            history_list.show_all()

        def checked(result):
            if not dialog_alive():
                return
            check_button.set_sensitive(True)
            if result.get("error"):
                cached = info_box.get("info")
                if isinstance(cached, dict):
                    cached_empty = (
                        "GitHub nie ma jeszcze opublikowanego wydania Veyra. Gdy pojawi się nowa wersja, zobaczysz ją tutaj."
                        if cached.get("no_releases") else
                        "Brak stabilnych wydań Veyra. Wersje testowe są widoczne na liście, ale nie można ich instalować."
                    )
                    render_history(cached.get("releases") or [], empty_text=cached_empty)
                    update_now_button.set_sensitive(bool(cached.get("update_available")))
                    last = int(self.settings.get("update_last_check", 0) or 0)
                    last_text = time.strftime("%d.%m.%Y, %H:%M", time.localtime(last)) if last else "nigdy"
                    status.set_text(
                        "Nie udało się odświeżyć danych z GitHuba. Pokazuję poprzednio pobraną listę "
                        f"(ostatnie udane sprawdzenie: {last_text}). Szczegóły: {result['error']}"
                    )
                else:
                    update_now_button.set_sensitive(False)
                    status.set_text(
                        "Nie udało się odświeżyć danych z GitHuba i nie ma jeszcze zapisanej historii. "
                        f"Sprawdź połączenie i dostęp do publicznego repozytorium. Szczegóły: {result['error']}"
                    )
                return
            info_box["info"] = result
            if result.get("no_releases"):
                empty_text = "GitHub nie ma jeszcze opublikowanego wydania Veyra. Gdy pojawi się nowa wersja, zobaczysz ją tutaj."
            elif result.get("no_stable_releases"):
                empty_text = "Brak stabilnych wydań Veyra. Wersje testowe są widoczne na liście, ale nie można ich instalować."
            else:
                empty_text = "Brak dodatkowych wydań do pokazania."
            render_history(result.get("releases") or [], empty_text=empty_text)
            now_text = time.strftime("%d.%m.%Y, %H:%M", time.localtime(int(self.settings.get("update_last_check", time.time()))))
            if result.get("update_available"):
                version = result.get("latest_version", "nowsza")
                status.set_text(
                    f"Dostępna jest wersja {version}. Rozwiń jej pozycję poniżej, aby przeczytać listę zmian. "
                    "Przed instalacją powstanie kopia zapasowa; po ponownym uruchomieniu masz 20 sekund na potwierdzenie."
                )
                update_now_button.set_sensitive(True)
                self._set_update_indicator(True, version)
            elif result.get("no_releases"):
                status.set_text(
                    f"Brak opublikowanych wydań Veyra. Sprawdzono {now_text}. "
                    "To nie jest błąd — nowa aktualizacja pojawi się tutaj po publikacji."
                )
                update_now_button.set_sensitive(False)
                self._set_update_indicator(False)
            elif result.get("no_stable_releases"):
                status.set_text(
                    f"GitHub ma tylko wersje testowe, bez stabilnego wydania. Sprawdzono {now_text}. "
                    "Wersje testowe są widoczne w historii, ale nie można ich instalować."
                )
                update_now_button.set_sensitive(False)
                self._set_update_indicator(False)
            else:
                status.set_text(f"Masz aktualną wersję Veyra Desktop {VERSION}. Ostatnie sprawdzenie: {now_text}.")
                update_now_button.set_sensitive(False)
                self._set_update_indicator(False)

        def do_check(*_args):
            repo = str(self.settings.get("update_repo") or "Johnecky7/Veyra-Desktop").strip()
            self.settings["update_repo"] = repo
            self.settings["update_later_version"] = ""
            save_json(SETTINGS_FILE, self.settings)
            status.set_text("Łączenie z GitHubem i pobieranie historii wydań…")
            check_button.set_sensitive(False)
            self._check_updates_async(repo, automatic=False, callback=checked, include_history=True)

        def update_finished(result, error):
            info_box["updating"] = False
            if not dialog_alive():
                return
            check_button.set_sensitive(True)
            later_button.set_sensitive(True)
            update_now_button.set_sensitive(bool(info_box.get("info", {}).get("update_available")))
            if error:
                status.set_text("Aktualizacja nie została zastosowana: " + str(error))
                return
            version = result.get("version", "nowsza")
            backup = result.get("backup", "")
            self.settings["update_available_version"] = ""
            self.settings["update_cache"] = {}
            self.settings["update_last_check"] = int(time.time())
            self.settings["update_later_version"] = ""
            save_json(SETTINGS_FILE, self.settings)
            self._set_update_indicator(False)
            status.set_text(
                f"Zainstalowano Veyra {version}. Kopia poprzedniej wersji: {backup}.\n"
                "Po ponownym uruchomieniu pojawi się 20-sekundowe okno: Zachowaj aktualizację albo Przywróć kopię."
            )
            if version_key(str(version)) >= version_key("0.10.0") and not Path("/usr/share/xsessions/veyra.desktop").is_file():
                self.notify(
                    "Veyra Desktop: pliki zostały zaktualizowane. Aby dodać osobną sesję na ekranie logowania, "
                    "uruchom w terminalu: bash ~/.local/share/macdock-glass/assets/veyra-desktop/register-session.sh"
                )
            info_box["restart"] = True
            dialog.response(Gtk.ResponseType.OK)

        def do_update(*_args):
            info = info_box.get("info")
            if not info or not info.get("update_available") or info_box["updating"]:
                return
            if not confirm_action(
                dialog, "Zainstalować aktualizację Veyra?",
                f"Veyra pobierze wersję {info.get('latest_version')}, sprawdzi archiwum, utworzy kopię zapasową i zaktualizuje pliki powłoki. Ustawienia użytkownika pozostaną bez zmian.",
                "Aktualizuj",
            ):
                return
            info_box["updating"] = True
            check_button.set_sensitive(False)
            update_now_button.set_sensitive(False)
            later_button.set_sensitive(False)
            status.set_text("Pobieranie aktualizacji, sprawdzanie archiwum i przygotowywanie kopii zapasowej…")

            def worker():
                try:
                    archive_path = download_release(info, Path.home() / ".cache" / "veyra-shell" / "updates")
                    result = install_release(
                        archive_path, expected_version=str(info.get("latest_version") or ""),
                        start_watchdog=True, confirmation_seconds=20,
                    )
                    error = None
                except Exception as exc:
                    result, error = None, str(exc)
                GLib.idle_add(update_finished, result, error)

            threading.Thread(target=worker, daemon=True, name="VeyraUpdateInstall").start()

        check_button.connect("clicked", do_check)
        update_now_button.connect("clicked", do_update)
        cached = info_box.get("info")
        if isinstance(cached, dict):
            if cached.get("no_releases"):
                cached_empty = "GitHub nie ma jeszcze opublikowanego wydania Veyra. Gdy pojawi się nowa wersja, zobaczysz ją tutaj."
            elif cached.get("no_stable_releases"):
                cached_empty = "Brak stabilnych wydań Veyra. Wersje testowe są widoczne na liście, ale nie można ich instalować."
            else:
                cached_empty = "Brak dodatkowych wydań do pokazania."
            render_history(cached.get("releases") or [], empty_text=cached_empty)
            update_now_button.set_sensitive(bool(cached.get("update_available")))
        else:
            render_history([])
        dialog.show_all()
        do_check()
        response = dialog.run()
        dialog.destroy()
        if self._update_info and self._update_info.get("update_available") and response == Gtk.ResponseType.CLOSE:
            self.settings["update_later_version"] = str(self._update_info.get("latest_version") or "")
            save_json(SETTINGS_FILE, self.settings)
        if info_box["restart"]:
            self._restart_after_update()
        return False

    def open_preferences(self):
        dialog = _new_modal_dialog("Veyra Desktop · Preferencje", self.dock)
        dialog.set_default_size(600, 540)
        dialog.add_button("Anuluj", Gtk.ResponseType.CANCEL)
        dialog.add_button("Zapisz", Gtk.ResponseType.OK)
        dialog.connect("destroy", lambda *_: self.dock._schedule_hide())
        area = dialog.get_content_area()
        area.set_spacing(8)
        area.set_margin_top(12); area.set_margin_bottom(12); area.set_margin_start(14); area.set_margin_end(14)
        notebook = Gtk.Notebook()
        area.pack_start(notebook, True, True, 0)

        general = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        general.set_margin_top(14); general.set_margin_start(14); general.set_margin_end(14)
        theme_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        theme_row.pack_start(Gtk.Label(label="Motyw interfejsu", xalign=0), True, True, 0)
        combo = Gtk.ComboBoxText()
        for label, key in (("Systemowy", "system"), ("Jasny", "light"), ("Ciemny", "dark")):
            combo.append(key, label)
        combo.set_active_id(self.settings.get("theme", "system"))
        theme_row.pack_end(combo, False, False, 0)
        general.pack_start(theme_row, False, False, 0)
        motion = Gtk.CheckButton(label="Ogranicz animacje")
        motion.set_active(bool(self.settings.get("reduced_motion")))
        general.pack_start(motion, False, False, 0)
        low_memory = Gtk.CheckButton(label="Tryb oszczędny Veyra · rzadsze odświeżanie interfejsu")
        low_memory.set_active(bool(self.settings.get("low_memory_mode", False)))
        general.pack_start(low_memory, False, False, 0)
        weather_enabled = Gtk.CheckButton(label="Pogoda w górnej części pulpitu (kolorowa karta)")
        weather_enabled.set_active(bool(self.settings.get("weather_enabled", False)))
        general.pack_start(weather_enabled, False, False, 0)
        music_enabled = Gtk.CheckButton(label="Pokazuj aktualnie odtwarzaną muzykę na dolnym docku")
        music_enabled.set_active(bool(self.settings.get("music_widget_enabled", True)))
        general.pack_start(music_enabled, False, False, 0)
        launch_animation = Gtk.CheckButton(label="Animuj ikonę przy kursorze podczas uruchamiania aplikacji")
        launch_animation.set_active(bool(self.settings.get("launch_animation", True)))
        general.pack_start(launch_animation, False, False, 0)
        delay_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        delay_row.pack_start(Gtk.Label(label="Opóźnienie chowania docka", xalign=0), True, True, 0)
        delay = Gtk.SpinButton.new_with_range(150, 1800, 50)
        delay.set_value(float(self.settings.get("dock_hide_delay_ms", 520)))
        delay_row.pack_end(delay, False, False, 0)
        general.pack_start(delay_row, False, False, 0)
        anim_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        anim_row.pack_start(Gtk.Label(label="Czas animacji (ms)", xalign=0), True, True, 0)
        anim = Gtk.SpinButton.new_with_range(120, 650, 10)
        anim.set_value(float(self.settings.get("animation_ms", 300)))
        anim_row.pack_end(anim, False, False, 0)
        general.pack_start(anim_row, False, False, 0)
        show_clock = Gtk.CheckButton(label="Pokazuj zegar na dolnym docku")
        show_clock.set_active(bool(self.settings.get("show_clock", True)))
        general.pack_start(show_clock, False, False, 0)
        auto_hide = Gtk.CheckButton(label="Automatycznie chowaj dolny dock")
        auto_hide.set_active(bool(self.settings.get("dock_auto_hide", True)))
        general.pack_start(auto_hide, False, False, 0)
        general.pack_start(Gtk.Label(label="Skróty: Super — przegląd okien i pulpitów · Alt+Tab — następne okno · Alt+Shift+Tab — poprzednie.", xalign=0, wrap=True), False, False, 0)
        notebook.append_page(general, Gtk.Label(label="Ogólne"))

        panel_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=13)
        panel_page.set_margin_top(14); panel_page.set_margin_start(14); panel_page.set_margin_end(14)
        panel_title = Gtk.Label(label="Wygląd naszego panelu", xalign=0)
        panel_title.get_style_context().add_class("popover-title")
        panel_page.pack_start(panel_title, False, False, 0)
        top_scale_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        top_scale_row.pack_start(Gtk.Label(label="Skala górnego paska", xalign=0), True, True, 0)
        top_scale = Gtk.SpinButton.new_with_range(70, 115, 5)
        top_scale.set_value(float(self.settings.get("topbar_scale", 88)))
        top_scale.set_numeric(True)
        top_scale_row.pack_end(top_scale, False, False, 0)
        panel_page.pack_start(top_scale_row, False, False, 0)
        dock_scale_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        dock_scale_row.pack_start(Gtk.Label(label="Skala dolnego docka", xalign=0), True, True, 0)
        dock_scale = Gtk.SpinButton.new_with_range(65, 120, 5)
        dock_scale.set_value(float(self.settings.get("dock_scale", 88)))
        dock_scale.set_numeric(True)
        dock_scale_row.pack_end(dock_scale, False, False, 0)
        panel_page.pack_start(dock_scale_row, False, False, 0)
        style_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        style_row.pack_start(Gtk.Label(label="Paleta kolorów", xalign=0), True, True, 0)
        style_combo = Gtk.ComboBoxText()
        for label, key in (("Liquid Glass", "liquid"), ("Midnight Graphite", "graphite"), ("Frost", "frost"), ("Aurora", "aurora"), ("Sunset", "sunset"), ("Emerald", "emerald"), ("Własny kolor", "custom"), ("Rainbow", "rainbow")):
            style_combo.append(key, label)
        style_combo.set_active_id(self.settings.get("panel_style", "liquid"))
        style_row.pack_end(style_combo, False, False, 0)
        panel_page.pack_start(style_row, False, False, 0)
        color_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        color_row.set_no_show_all(True)
        color_row.pack_start(Gtk.Label(label="Własny kolor akcentu", xalign=0), True, True, 0)
        color_button = Gtk.ColorButton()
        initial_color = Gdk.RGBA()
        initial_color.parse(str(self.settings.get("panel_custom_color", "#6587bd")))
        color_button.set_rgba(initial_color)
        color_row.pack_end(color_button, False, False, 0)
        color_row.set_visible(style_combo.get_active_id() == "custom")
        panel_page.pack_start(color_row, False, False, 0)
        rainbow_motion = Gtk.CheckButton(label="Animuj kolory Rainbow (płynna zmiana barw)")
        rainbow_motion.set_active(bool(self.settings.get("rainbow_animate", False)))
        rainbow_motion.set_sensitive(style_combo.get_active_id() == "rainbow")
        def style_changed(combo_widget):
            rainbow_motion.set_sensitive(combo_widget.get_active_id() == "rainbow")
            color_row.set_visible(combo_widget.get_active_id() == "custom")
        style_combo.connect("changed", style_changed)
        panel_page.pack_start(rainbow_motion, False, False, 0)
        icon_theme_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon_theme_row.pack_start(Gtk.Label(label="Zestaw ikon Veyra", xalign=0), True, True, 0)
        icon_theme_combo = Gtk.ComboBoxText()
        icon_theme_combo.append("system", "Systemowe (motyw XFCE)")
        icon_theme_combo.append("Veyra", "Veyra – własne ikony folderów i dysków")
        icon_theme_combo.append("Papirus", "Papirus – kolorowe ikony")
        icon_theme_combo.set_active_id(self.settings.get("icon_theme", "system"))
        icon_theme_row.pack_end(icon_theme_combo, False, False, 0)
        panel_page.pack_start(icon_theme_row, False, False, 0)
        icon_size_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon_size_row.pack_start(Gtk.Label(label="Rozmiar ikon docka", xalign=0), True, True, 0)
        icon_size = Gtk.SpinButton.new_with_range(18, 36, 1)
        icon_size.set_value(float(self.settings.get("dock_icon_size", 25)))
        icon_size_row.pack_end(icon_size, False, False, 0)
        panel_page.pack_start(icon_size_row, False, False, 0)
        workspace_switcher = Gtk.CheckButton(label="Pokazuj przełącznik obszarów roboczych w docku")
        workspace_switcher.set_active(bool(self.settings.get("show_workspace_switcher", True)))
        panel_page.pack_start(workspace_switcher, False, False, 0)
        cursor_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        cursor_row.pack_start(Gtk.Label(label="Kursor Veyra", xalign=0), True, True, 0)
        cursor_combo = Gtk.ComboBoxText()
        for key, label in (("system", "Systemowy"), ("Veyra-Obsidian", "Veyra Obsidian – czarny"), ("Veyra-Pearl", "Veyra Pearl – biały")):
            cursor_combo.append(key, label)
        cursor_combo.set_active_id(self.settings.get("cursor_theme", "system"))
        cursor_row.pack_end(cursor_combo, False, False, 0)
        panel_page.pack_start(cursor_row, False, False, 0)
        cursor_size_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        cursor_size_row.pack_start(Gtk.Label(label="Rozmiar kursora", xalign=0), True, True, 0)
        cursor_size = Gtk.SpinButton.new_with_range(18, 48, 2)
        cursor_size.set_value(float(self.settings.get("cursor_size", 24)))
        cursor_size_row.pack_end(cursor_size, False, False, 0)
        panel_page.pack_start(cursor_size_row, False, False, 0)
        cursor_shake = Gtk.CheckButton(label="Powiększ kursor po szybkim potrząśnięciu")
        cursor_shake.set_active(bool(self.settings.get("cursor_shake_to_locate", True)))
        panel_page.pack_start(cursor_shake, False, False, 0)
        cursor_shake_hint = Gtk.Label(
            label="Szybko porusz wskaźnikiem w lewo i prawo — powiększy się na chwilę. Bez ogonka i dodatkowej nakładki.",
            xalign=0, wrap=True,
        )
        cursor_shake_hint.get_style_context().add_class("popover-subtitle")
        panel_page.pack_start(cursor_shake_hint, False, False, 0)
        forge_button = Gtk.Button(label="Otwórz Veyra Forge · modyfikacje systemu")
        forge_button.get_style_context().add_class("popover-action")
        forge_button.connect("clicked", lambda *_: (dialog.response(Gtk.ResponseType.CANCEL), launch_detached(["veyra-forge"])))
        panel_page.pack_start(forge_button, False, False, 0)
        hint = Gtk.Label(label="Dostosuj rozmiar obu pasków, paletę kolorów, kursor i animacje. Rainbow może być statyczny lub animowany.", xalign=0, wrap=True)
        hint.get_style_context().add_class("popover-subtitle")
        panel_page.pack_start(hint, False, False, 0)
        notebook.append_page(panel_page, Gtk.Label(label="Panel"))

        wallpaper_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        wallpaper_page.set_margin_top(16); wallpaper_page.set_margin_start(16); wallpaper_page.set_margin_end(16)
        wallpaper_title = Gtk.Label(label="Veyra Aurora · tapeta i HUD", xalign=0)
        wallpaper_title.get_style_context().add_class("popover-title")
        wallpaper_page.pack_start(wallpaper_title, False, False, 0)
        wallpaper_path = str(self.settings.get("wallpaper_file") or "Wybierz tapetę Veyra Aurora")
        wallpaper_label = Gtk.Label(label=wallpaper_path, xalign=0, wrap=True)
        wallpaper_label.get_style_context().add_class("popover-subtitle")
        wallpaper_page.pack_start(wallpaper_label, False, False, 0)
        wallpaper_open = Gtk.Button(label="Otwórz Veyra Wallpaper · zdjęcie / nagranie / Live Scene")
        wallpaper_open.get_style_context().add_class("popover-action")
        wallpaper_open.connect("clicked", lambda *_: launch_detached(["veyra-wallpaper"]))
        wallpaper_page.pack_start(wallpaper_open, False, False, 0)
        image_open = Gtk.Button(label="Otwórz Veyra Images · przeglądarka zdjęć")
        image_open.get_style_context().add_class("popover-action")
        image_open.connect("clicked", lambda *_: launch_detached(["veyra-images"]))
        wallpaper_page.pack_start(image_open, False, False, 0)
        hud_note = Gtk.Label(label="Pogoda wykorzystuje Open-Meteo i przybliżoną lokalizację IP. Dolny dock może pokazywać bieżący utwór z odtwarzacza zgodnego z MPRIS (playerctl).", xalign=0, wrap=True)
        hud_note.get_style_context().add_class("popover-subtitle")
        wallpaper_page.pack_start(hud_note, False, False, 0)
        notebook.append_page(wallpaper_page, Gtk.Label(label="Tapeta i HUD"))

        updates_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        updates_page.set_margin_top(16); updates_page.set_margin_start(16); updates_page.set_margin_end(16)
        updates_title = Gtk.Label(label="Veyra Update Center", xalign=0)
        updates_title.get_style_context().add_class("popover-title")
        updates_page.pack_start(updates_title, False, False, 0)
        updates_page.pack_start(Gtk.Label(label="Veyra samodzielnie sprawdza oficjalny kanał aktualizacji. Nie musisz wpisywać repozytorium ani podawać adresu wydania.", xalign=0, wrap=True), False, False, 0)
        update_auto = Gtk.CheckButton(label="Automatycznie sprawdzaj co 3 minuty")
        update_auto.set_active(bool(self.settings.get("update_auto_check", True)))
        updates_page.pack_start(update_auto, False, False, 0)
        update_button_pref = Gtk.Button(label="Otwórz Update Center")
        update_button_pref.get_style_context().add_class("popover-action")
        update_button_pref.connect("clicked", lambda *_: (dialog.response(Gtk.ResponseType.CANCEL), GLib.idle_add(self.show_update_center)))
        updates_page.pack_start(update_button_pref, False, False, 0)
        updates_page.pack_start(Gtk.Label(label="Aktualizacja dotyczy plików Veyra Desktop, zasobów, ikon i wbudowanych modów. Ustawienia oraz przypięte aplikacje zostają zachowane; przed zmianą powstaje kopia zapasowa.", xalign=0, wrap=True), False, False, 0)
        notebook.append_page(updates_page, Gtk.Label(label="Aktualizacje"))

        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            self.settings.update({
                "theme": combo.get_active_id() or "system",
                "reduced_motion": motion.get_active(),
                "low_memory_mode": low_memory.get_active(),
                "weather_enabled": weather_enabled.get_active(),
                "music_widget_enabled": music_enabled.get_active(),
                "launch_animation": launch_animation.get_active(),
                "gpu_monitor_enabled": False,
                "pointer_trail": False,
                "cursor_theme": cursor_combo.get_active_id() or "system",
                "cursor_size": int(cursor_size.get_value()),
                "cursor_shake_to_locate": bool(cursor_shake.get_active()),
                "dock_hide_delay_ms": int(delay.get_value()),
                "animation_ms": int(anim.get_value()),
                "dock_auto_hide": auto_hide.get_active(),
                "show_clock": show_clock.get_active(),
                "topbar_scale": int(top_scale.get_value()),
                "dock_scale": int(dock_scale.get_value()),
                "show_workspace_switcher": workspace_switcher.get_active(),
                "icon_theme": icon_theme_combo.get_active_id() or "system",
                "dock_icon_size": int(icon_size.get_value()),
                "panel_style": style_combo.get_active_id() or "liquid",
                "rainbow_animate": bool(rainbow_motion.get_active()),
                "weather_display_mode": str(self.settings.get("weather_display_mode") or "inline"),
                "panel_custom_color": "#{:02x}{:02x}{:02x}".format(
                    int(color_button.get_rgba().red * 255),
                    int(color_button.get_rgba().green * 255),
                    int(color_button.get_rgba().blue * 255)),
                "update_repo": str(self.settings.get("update_repo") or "Johnecky7/Veyra-Desktop"),
                "update_auto_check": bool(update_auto.get_active()),
            })
            save_json(SETTINGS_FILE, self.settings)
            wanted_interval = 12000 if self.settings.get("low_memory_mode", False) else 8000
            if wanted_interval != self.ui_refresh_interval:
                if self.ui_refresh_source:
                    remove_glib_source(self.ui_refresh_source)
                self.ui_refresh_interval = wanted_interval
                self.ui_refresh_source = GLib.timeout_add(self.ui_refresh_interval, self.refresh_ui)
            self._apply_cursor_settings_async()
            if self.settings["theme"] != self._theme_choice:
                self._theme_choice = self.settings["theme"]
                self.theme = detect_theme(self.settings)
                add_css(self.theme, self.settings)
            else:
                apply_panel_appearance(self.settings, self._rainbow_hue)
            self._sync_rainbow_animation()
            self.apply_icon_theme()
            self.apply_panel_scale()
            self.topbar._apply_weather_mode()
            self._sync_weather_timer()
            self.dock._apply_music_visibility()
            self.dock._tick_music()
            if self.pointer_fx is not None:
                self.pointer_fx.destroy()
                self.pointer_fx = None
            self.dock.clock.set_visible(bool(self.settings.get("show_clock", True)))
            self.dock.workspace_switcher.set_visible(bool(self.settings.get("show_workspace_switcher", True)))
            self._sync_wallpaper_cycle()
            if self.settings.get("dock_auto_hide", True):
                self.dock.hide_dock()
            else:
                self.dock.show_dock()
            self.notify("Zapisano ustawienia panelu Veyra.")
        dialog.destroy()

    def quit_and_restore_panels(self):
        """Stop Veyra cleanly and return control to the original XFCE session."""
        if getattr(self, "_shutdown_started", False):
            return
        self._shutdown_started = True
        # Restore the normal cursor size before returning control to XFCE.
        self._stop_cursor_shake_monitor()
        if getattr(self, "launch_feedback", None) is not None:
            self.launch_feedback.stop()
        # First stop all periodic work so no callback touches a destroyed widget.
        self.close_control_socket()
        for source_name in ("_update_timer", "_update_periodic_source"):
            source_id = getattr(self, source_name, None)
            if source_id:
                remove_glib_source(source_id)
                setattr(self, source_name, None)
        minimize_controller = getattr(self, "minimize_overlay", None)
        if minimize_controller is not None:
            minimize_controller.destroy()
        for icon in getattr(getattr(self, "dock", None), "icons", []):
            for source_attr in ("_minimize_pulse_source", "_launch_pulse_source"):
                source_id = getattr(icon, source_attr, None)
                if source_id:
                    remove_glib_source(source_id)
                    setattr(icon, source_attr, None)
        for window_name in (
            "launcher_overlay", "overview", "window_switcher", "transition",
            "minimize_overlay", "topbar", "dock", "pointer_fx",
        ):
            window = getattr(self, window_name, None)
            if window is None:
                continue
            try:
                window.hide()
                window.destroy()
            except Exception:
                pass
        self.pointer_fx = None
        shortcutctl = DATA_DIR / "shortcutctl.py"
        if shortcutctl.exists():
            subprocess.run([sys.executable, str(shortcutctl), "restore"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=6, check=False)
        panelctl = DATA_DIR / "panelctl.py"
        if panelctl.exists():
            subprocess.run([sys.executable, str(panelctl), "restore"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=6, check=False)
        try:
            Gtk.main_quit()
        except Exception:
            pass

    def set_theme(self, theme):
        self.settings["theme"] = theme
        self._theme_choice = theme
        self.theme = detect_theme(self.settings)
        save_json(SETTINGS_FILE, self.settings)
        add_css(self.theme, self.settings)
        self.notify("Zapisano motyw Veyra Desktop.")

    def rebuild_icons(self):
        for child in self.dock.icon_row.get_children():
            self.dock.icon_row.remove(child)
        self.dock.icons.clear()
        loaded = load_json(LAUNCHERS_FILE, DEFAULT_LAUNCHERS)
        self.launchers = [item for item in loaded if isinstance(item, dict) and item.get("name") and item.get("command")] if isinstance(loaded, list) else DEFAULT_LAUNCHERS.copy()
        for item in self.launchers:
            self.dock._append_icon(item)
        self.dock.update_active_markers()

    def show(self):
        self.topbar.show_all()
        self.topbar.refresh()
        self.dock.show_all()
        self.dock.workspace_switcher.set_visible(bool(self.settings.get("show_workspace_switcher", True)))
        self.dock.clock.set_visible(bool(self.settings.get("show_clock", True)))
        self.dock._measure_and_position()
        if read_pending_update():
            GLib.timeout_add(900, self._show_pending_update_confirmation)
        if self.settings.get("dock_auto_hide", True):
            self.dock.hide_dock()
        else:
            self.dock.show_dock()


def hide_xfce_panels():
    script = DATA_DIR / "panelctl.py"
    if script.exists():
        subprocess.run([sys.executable, str(script), "hide"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)


def _hide_legacy_panels_after_shell_maps(app):
    """Only replace XFCE's panel after both Veyra bars have actually mapped."""
    if getattr(app, "_shutdown_started", False):
        return False
    app._startup_check_attempts = getattr(app, "_startup_check_attempts", 0) + 1
    try:
        ready = (
            app.topbar.get_visible() and app.topbar.get_realized()
            and app.dock.get_visible() and app.dock.get_realized()
        )
    except Exception:
        ready = False
    if ready:
        app.startup_hide_source = None
        hide_xfce_panels()
        return False
    if app._startup_check_attempts >= 14:
        app.startup_hide_source = None
        print("Veyra Shell: własne paski nie zostały poprawnie wyświetlone; pozostawiam panel XFCE bez zmian.", file=sys.stderr)
        return False
    return True


def send_control_command(command: str) -> bool:
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        sock.settimeout(.35)
        sock.sendto(command.encode("utf-8"), str(CONTROL_SOCKET))
        sock.close()
        return True
    except OSError:
        return False


_FATAL_LOG_STREAM = None


def enable_fatal_crash_log() -> None:
    """Record Python thread stacks when a native GTK/GObject library crashes.

    This is diagnostic only: a SIGSEGV in a C extension cannot be caught by
    normal Python exception handlers. The file stays open for faulthandler.
    """
    global _FATAL_LOG_STREAM
    try:
        log_dir = Path.home() / ".cache" / "veyra-shell"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "fatal-crash.log"
        if log_path.exists() and log_path.stat().st_size > 2_000_000:
            rotated = log_dir / "fatal-crash.log.1"
            rotated.unlink(missing_ok=True)
            log_path.replace(rotated)
        _FATAL_LOG_STREAM = log_path.open("a", encoding="utf-8", buffering=1)
        _FATAL_LOG_STREAM.write(f"\n\n=== Veyra {VERSION} start {time.strftime('%Y-%m-%d %H:%M:%S')} pid={os.getpid()} ===\n")
        faulthandler.enable(file=_FATAL_LOG_STREAM, all_threads=True)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Veyra: nie udało się włączyć diagnostyki awarii: {exc}", file=sys.stderr)


def main() -> int:
    if "--version" in sys.argv:
        print(f"{APP_NAME} {VERSION}")
        return 0
    if "--background" in sys.argv:
        if send_control_command("raise"):
            return 0
        try:
            log_dir = Path.home() / ".cache" / "veyra-shell"
            log_dir.mkdir(parents=True, exist_ok=True)
            log_path = log_dir / "veyra-shell.log"
            if log_path.exists() and log_path.stat().st_size > 2_000_000:
                rotated = log_dir / "veyra-shell.log.1"
                rotated.unlink(missing_ok=True)
                log_path.replace(rotated)
            with log_path.open("a", encoding="utf-8") as log_stream:
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).resolve())],
                    stdin=subprocess.DEVNULL, stdout=log_stream, stderr=subprocess.STDOUT,
                    start_new_session=True, close_fds=True,
                )
            return 0
        except OSError as exc:
            print(f"Veyra Shell: nie udało się uruchomić w tle: {exc}", file=sys.stderr)
            return 1
    enable_fatal_crash_log()
    command_map = {
        "--overview": "overview",
        "--launcher": "launcher",
        "--switcher": "switch-next",
        "--switcher-back": "switch-back",
        "--switcher-commit": "switch-commit",
        "--disable-pointer-fx": "disable-pointer-fx",
        "--quit": "quit",
    }
    for arg, command in command_map.items():
        if arg in sys.argv:
            if send_control_command(command):
                return 0
            if command == "quit":
                print("Veyra Shell nie jest uruchomiony.", file=sys.stderr)
                return 1
            print("Veyra Shell nie jest uruchomiony. Uruchom go poleceniem: veyra-shell", file=sys.stderr)
            return 1
    if not os.environ.get("DISPLAY") or os.environ.get("XDG_SESSION_TYPE", "x11").lower() == "wayland":
        print(f"Veyra Shell {VERSION} wymaga sesji X11 z usługami XFCE. Wybierz XFCE albo Veyra Desktop na ekranie logowania.", file=sys.stderr)
        return 2
    if send_control_command("raise"):
        return 0
    try:
        app = MacDockApp()
    except Exception as exc:
        print(f"Veyra Shell: nie udało się zainicjalizować interfejsu: {exc}", file=sys.stderr)
        return 1

    def request_shutdown(_signum=None, _frame=None):
        # Python signal handlers run on the main interpreter thread. Schedule
        # GTK work on the GLib main loop rather than touching widgets directly.
        try:
            GLib.idle_add(app.quit_and_restore_panels)
        except Exception:
            pass

    previous_sigint = signal.signal(signal.SIGINT, request_shutdown)
    previous_sigterm = signal.signal(signal.SIGTERM, request_shutdown)
    try:
        # Map Veyra first. The legacy XFCE panel is hidden only after both
        # replacement windows are realized, so a failed GUI startup is safe.
        app.show()
        app._startup_check_attempts = 0
        app.startup_hide_source = GLib.timeout_add(150, _hide_legacy_panels_after_shell_maps, app)
        Gtk.main()
    except KeyboardInterrupt:
        # Defensive fallback for Python/GTK builds that still raise KeyboardInterrupt.
        app.quit_and_restore_panels()
    finally:
        try:
            if not getattr(app, "_shutdown_started", False):
                app.quit_and_restore_panels()
        finally:
            app.close_control_socket()
            signal.signal(signal.SIGINT, previous_sigint)
            signal.signal(signal.SIGTERM, previous_sigterm)
    return 0


if __name__ == "__main__":
    sys.exit(main())
