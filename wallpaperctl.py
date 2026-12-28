#!/usr/bin/env python3
"""Safe user-level XFCE wallpaper controller for Veyra Shell."""
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path

HOME = Path.home()
CONFIG = HOME / '.config' / 'macdock-glass'
BACKUP = CONFIG / 'wallpaper-backup.json'
SUPPORTED = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}


def run(args, timeout=8):
    try:
        return subprocess.run(args, text=True, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def properties():
    result = run(['xfconf-query', '-c', 'xfce4-desktop', '-lv'])
    values = {}
    if result and result.returncode == 0:
        for line in result.stdout.splitlines():
            parts = line.split(None, 1)
            if len(parts) == 2:
                prop = parts[0].rstrip(':')
                value = parts[1].lstrip(': ').strip()
                if '/backdrop/' in prop:
                    values[prop] = value
    return values


def write(prop, value, kind='string'):
    result = run(['xfconf-query', '-c', 'xfce4-desktop', '-p', prop, '-s', str(value)])
    if result and result.returncode == 0:
        return True
    result = run(['xfconf-query', '-c', 'xfce4-desktop', '-p', prop, '--create', '-t', kind, '-s', str(value)])
    return bool(result and result.returncode == 0)


def apply(path: str, reload_desktop: bool = True) -> int:
    image = Path(path).expanduser().resolve()
    if not image.is_file() or image.suffix.lower() not in SUPPORTED:
        print(f'Nieobsługiwany lub nieistniejący plik tapety: {image}', file=sys.stderr)
        return 2
    CONFIG.mkdir(parents=True, exist_ok=True)
    current = properties()
    image_props = {k: v for k, v in current.items() if k.endswith('/last-image')}
    style_props = {k: v for k, v in current.items() if k.endswith('/image-style')}
    if not image_props:
        image_props = {'/backdrop/screen0/monitor0/workspace0/last-image': ''}
    if not BACKUP.exists():
        snapshot = {'image': image_props, 'style': style_props}
        BACKUP.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    ok = True
    for prop in image_props:
        ok = write(prop, str(image), 'string') and ok
    if not style_props:
        style_props = {'/backdrop/screen0/monitor0/workspace0/image-style': '5'}
    for prop in style_props:
        ok = write(prop, '5', 'int') and ok  # zoomed/fill
    if reload_desktop:
        run(['xfdesktop', '--reload'])
    if not ok:
        print('Nie udało się zmienić wszystkich właściwości tapety. Sprawdź xfconf-query.', file=sys.stderr)
        return 1
    print(f'Ustawiono tapetę: {image}')
    return 0


def restore() -> int:
    if not BACKUP.exists():
        print('Brak kopii poprzedniej tapety.')
        return 0
    try:
        saved = json.loads(BACKUP.read_text(encoding='utf-8'))
    except Exception as exc:
        print(f'Nie można odczytać kopii tapety: {exc}', file=sys.stderr)
        return 1
    ok = True
    for group in ('image', 'style'):
        for prop, value in saved.get(group, {}).items():
            ok = write(prop, value, 'string' if group == 'image' else 'int') and ok
    run(['xfdesktop', '--reload'])
    print('Przywrócono poprzednią tapetę.' if ok else 'Częściowo przywrócono tapetę; część właściwości xfconf nie odpowiedziała.')
    return 0 if ok else 1


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == 'apply':
        return apply(sys.argv[2], reload_desktop='--no-reload' not in sys.argv[3:])
    if len(sys.argv) == 2 and sys.argv[1] == 'restore':
        return restore()
    if len(sys.argv) == 2 and sys.argv[1] == 'status':
        for key, value in properties().items():
            if key.endswith('/last-image'):
                print(f'{key} = {value}')
        return 0
    print('Użycie: wallpaperctl.py apply <plik-obrazka>|restore|status', file=sys.stderr)
    return 2

if __name__ == '__main__':
    raise SystemExit(main())
