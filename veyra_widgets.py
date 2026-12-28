#!/usr/bin/env python3
"""Small, dependency-free parsers used by Veyra's weather and MPRIS widgets."""
from __future__ import annotations

from typing import Any


WEATHER_CONDITIONS: dict[int, tuple[str, str]] = {
    0: ("Bezchmurnie", "sun"),
    1: ("Przeważnie pogodnie", "partly"),
    2: ("Częściowe zachmurzenie", "partly"),
    3: ("Pochmurno", "cloud"),
    45: ("Mgła", "fog"),
    48: ("Mgła osadzająca szadź", "fog"),
    51: ("Lekka mżawka", "drizzle"),
    53: ("Mżawka", "drizzle"),
    55: ("Intensywna mżawka", "rain"),
    56: ("Marznąca mżawka", "drizzle"),
    57: ("Silna marznąca mżawka", "rain"),
    61: ("Lekki deszcz", "rain"),
    63: ("Deszcz", "rain"),
    65: ("Silny deszcz", "rain"),
    66: ("Marznący deszcz", "rain"),
    67: ("Silny marznący deszcz", "rain"),
    71: ("Lekki śnieg", "snow"),
    73: ("Śnieg", "snow"),
    75: ("Intensywny śnieg", "snow"),
    77: ("Śnieg ziarnisty", "snow"),
    80: ("Przelotny deszcz", "rain"),
    81: ("Przelotne opady", "rain"),
    82: ("Ulewne przelotne opady", "rain"),
    85: ("Przelotny śnieg", "snow"),
    86: ("Silny przelotny śnieg", "snow"),
    95: ("Burza", "thunder"),
    96: ("Burza z gradem", "thunder"),
    99: ("Silna burza z gradem", "thunder"),
}


def weather_condition(code: int, is_day: bool = True) -> tuple[str, str]:
    """Return a Polish condition label and a weather SVG key."""
    try:
        numeric_code = int(code)
    except (TypeError, ValueError):
        numeric_code = -1
    if numeric_code == 0 and not is_day:
        return "Bezchmurna noc", "night"
    return WEATHER_CONDITIONS.get(numeric_code, ("Warunki zmienne", "partly"))


def parse_playerctl_output(output: str) -> dict[str, str] | None:
    """Choose the playing MPRIS player, otherwise the first available player."""
    players: list[dict[str, str]] = []
    for raw_line in str(output or "").splitlines():
        fields = raw_line.split("\t", 3)
        if len(fields) < 4:
            continue
        status, title, artist, player_name = (part.strip() for part in fields)
        if not title and not artist:
            continue
        players.append({
            "status": status.casefold() or "unknown",
            "title": title[:160] or "Nieznany utwór",
            "artist": artist[:160],
            "player": player_name[:80],
        })
    if not players:
        return None
    return next((player for player in players if player["status"] == "playing"), players[0])


def compact_track_label(state: dict[str, Any] | None, max_length: int = 24) -> str:
    """Create a short, readable dock label without losing full metadata."""
    if not state:
        return "Brak muzyki"
    title = str(state.get("title") or "Nieznany utwór").strip()
    artist = str(state.get("artist") or "").strip()
    text = f"{title} · {artist}" if artist else title
    text = " ".join(text.split())
    if len(text) <= max_length:
        return text
    return text[: max(1, max_length - 1)].rstrip() + "…"
