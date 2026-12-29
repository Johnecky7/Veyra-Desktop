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


def parse_playerctl_output(output: str) -> dict[str, Any] | None:
    """Parse playerctl metadata, including duration when exposed by MPRIS."""
    players: list[dict[str, Any]] = []
    for raw_line in str(output or "").splitlines():
        fields = raw_line.split("\t")
        if len(fields) < 4:
            continue
        status, title, artist, player_name = (part.strip() for part in fields[:4])
        if not title and not artist:
            continue
        duration_seconds = 0.0
        if len(fields) >= 5:
            try:
                # mpris:length is expressed in microseconds.
                duration_seconds = max(0.0, int(fields[4].strip()) / 1_000_000.0)
            except (TypeError, ValueError, OverflowError):
                duration_seconds = 0.0
        players.append({
            "status": status.casefold() or "unknown",
            "title": title[:160] or "Nieznany utwór",
            "artist": artist[:160],
            "player": player_name[:80],
            "duration_seconds": duration_seconds,
        })
    if not players:
        return None
    return next((player for player in players if player["status"] == "playing"), players[0])


def parse_geolocation_payload(provider: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize common IP geolocation API responses and reject bad coordinates."""
    if not isinstance(payload, dict):
        return None
    provider = str(provider or "").casefold()
    try:
        if provider == "ipwho":
            if payload.get("success") is False:
                return None
            latitude = float(payload.get("latitude"))
            longitude = float(payload.get("longitude"))
            city = str(payload.get("city") or "").strip()
            region = str(payload.get("region") or "").strip()
            country = str(payload.get("country") or "").strip()
            ip = str(payload.get("ip") or "").strip()
        elif provider == "ipinfo":
            coordinates = str(payload.get("loc") or "").split(",", 1)
            if len(coordinates) != 2:
                return None
            latitude, longitude = map(float, coordinates)
            city = str(payload.get("city") or "").strip()
            region = str(payload.get("region") or "").strip()
            country = str(payload.get("country") or "").strip()
            ip = str(payload.get("ip") or "").strip()
        else:  # ipapi.co compatible response
            latitude = float(payload.get("latitude"))
            longitude = float(payload.get("longitude"))
            city = str(payload.get("city") or "").strip()
            region = str(payload.get("region") or "").strip()
            country = str(payload.get("country_name") or payload.get("country") or "").strip()
            ip = str(payload.get("ip") or "").strip()
    except (TypeError, ValueError, OverflowError):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    if latitude == 0 and longitude == 0:
        return None
    parts = []
    if city:
        parts.append(city)
    if region and region.casefold() not in {part.casefold() for part in parts}:
        parts.append(region)
    if not parts and country:
        parts.append(country)
    return {
        "latitude": latitude,
        "longitude": longitude,
        "city": city,
        "region": region,
        "country": country,
        "location": ", ".join(parts) or "Przybliżona lokalizacja",
        "ip": ip,
        "provider": provider or "ipapi",
    }


def format_media_time(seconds: float) -> str:
    """Format a media position as m:ss or h:mm:ss."""
    try:
        value = max(0, int(float(seconds)))
    except (TypeError, ValueError, OverflowError):
        value = 0
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"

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


def parse_ip_command_output(address_json: str, route4_json: str = "", route6_json: str = "") -> dict[str, Any]:
    """Normalize `ip -j address` and default-route JSON for the network panel."""
    import ipaddress
    try:
        address_rows = __import__("json").loads(address_json or "[]")
    except (TypeError, ValueError):
        address_rows = []
    interfaces: list[dict[str, Any]] = []
    if isinstance(address_rows, list):
        for row in address_rows:
            if not isinstance(row, dict):
                continue
            name = str(row.get("ifname") or "").strip()
            if not name or name == "lo":
                continue
            addresses: list[str] = []
            for info in row.get("addr_info", []) if isinstance(row.get("addr_info"), list) else []:
                if not isinstance(info, dict):
                    continue
                raw = str(info.get("local") or "").strip()
                if not raw or info.get("tentative") or info.get("dadfailed") or info.get("deprecated"):
                    continue
                try:
                    addr = ipaddress.ip_address(raw.split("%", 1)[0])
                except ValueError:
                    continue
                if addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
                    continue
                prefix = info.get("prefixlen")
                addresses.append(f"{addr}/{prefix}" if prefix is not None else str(addr))
            if addresses:
                interfaces.append({"name": name, "state": str(row.get("operstate") or "UNKNOWN"), "addresses": addresses})

    gateways: list[dict[str, str]] = []
    for family, raw in (("IPv4", route4_json), ("IPv6", route6_json)):
        try:
            routes = __import__("json").loads(raw or "[]")
        except (TypeError, ValueError):
            routes = []
        if not isinstance(routes, list):
            continue
        for route in routes:
            if not isinstance(route, dict) or route.get("dst", "default") != "default":
                continue
            gateway = str(route.get("gateway") or "").strip()
            dev = str(route.get("dev") or "").strip()
            if gateway:
                try:
                    ipaddress.ip_address(gateway.split("%", 1)[0])
                except ValueError:
                    continue
            gateways.append({"family": family, "gateway": gateway or "(brak)", "interface": dev or "(nieznany)"})
    return {"interfaces": interfaces, "gateways": gateways}


def valid_ip_address(value: str, *, public: bool = False) -> str | None:
    """Return canonical IPv4/IPv6 text, optionally rejecting non-public ranges."""
    import ipaddress
    try:
        address = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None
    if address.is_unspecified or address.is_loopback or address.is_link_local or address.is_multicast:
        return None
    if public and not address.is_global:
        return None
    return str(address)
