#!/usr/bin/env python3
"""Headless RecompLauncher setup. This runs locally on the player's machine."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import install

ROOT = install.ROOT
LOCAL = ROOT / 'local'
STATE = install.STATE
READY = LOCAL / 'recomplauncher-ready'
RUNTIME = LOCAL / 'nxrt/bin/nxrt'
ROMFS = LOCAL / 'install/tomodachi/exefs/romfs.bin'


def wrong_input(field, message):
    print(f'wrong-input {field} {message}', flush=True)
    raise SystemExit(2)


def selection(path, field):
    try:
        path = Path(path).resolve(strict=True)
        if not path.is_file() or not path.stat().st_size:
            raise OSError
        return path
    except OSError:
        wrong_input(field, 'Choose a readable, non-empty file.')


def identity(path):
    if path is None:
        return None
    stat = path.stat()
    return [str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def invalidate(*stages):
    for i, (key, _, _) in enumerate(install.STEPS, 1):
        if key in stages:
            for path in install.stage_paths(i, key):
                path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', required=True)
    parser.add_argument('--prod', required=True)
    parser.add_argument('--title')
    args = parser.parse_args()
    if os.environ.get('RECOMPLAUNCHER') != '1' or not os.environ.get('RECOMPLAUNCHER_DATA'):
        sys.exit('Run this setup from RecompLauncher.')

    READY.unlink(missing_ok=True)
    game = selection(args.game, 'game')
    try:
        with game.open('rb') as file:
            if game.suffix.lower() != '.nsp' or file.read(4) != b'PFS0':
                wrong_input('game', 'Choose your base-game NSP (version 1.0.0, without updates).')
    except OSError:
        wrong_input('game', 'RecompLauncher could not read the NSP.')
    prod = selection(args.prod, 'prod')
    title = selection(args.title, 'title') if args.title else None
    for field, key in [('prod', prod), ('title', title)]:
        if key is not None and (key.suffix.lower() != '.keys' or not os.access(key, os.R_OK)):
            wrong_input(field, 'Choose the corresponding .keys file from your own console.')

    # The regular installer's .ok files support resume; do not reuse their game-dependent
    # stages after the selected files change. Do not remove anyone's saves or profiles.
    STATE.mkdir(parents=True, exist_ok=True)
    previous_selection = STATE / 'recomplauncher-inputs.json'
    current = json.dumps([identity(path) for path in (game, prod, title)])
    previous = previous_selection.read_text() if previous_selection.is_file() else None
    if current != previous:
        invalidate('choose', 'dump', 'export', 'slim', 'package', 'install', 'nxrt', 'shortcut')
        install.atomic_write_text(previous_selection, current)
    if not ROMFS.is_file():
        invalidate('install', 'nxrt', 'shortcut')
    if not os.access(RUNTIME, os.X_OK):
        invalidate('nxrt', 'shortcut')

    # Xvfb is required only if the AOT export runs. Linux setup never opens the
    # project's file picker, terminal wrapper, shortcut prompt or cleanup prompt.
    env = dict(os.environ, TOMODACHI_NSP=str(game), TOMODACHI_PROD_KEYS=str(prod),
               TOMODACHI_TITLE_KEYS=str(title) if title else '')
    with subprocess.Popen([sys.executable, '-u', 'scripts/install.py'], cwd=ROOT, env=env,
                          stdin=subprocess.DEVNULL) as process:
        while True:
            try:
                code = process.wait(timeout=60)
                break
            except subprocess.TimeoutExpired:
                print('Tomodachi setup is still running.', flush=True)
    if code:
        return code
    if not os.access(RUNTIME, os.X_OK) or not ROMFS.is_file():
        sys.exit('Setup finished without the runtime or game data. Check the full setup log.')
    install.atomic_write_text(READY, 'ready\n')
    print('progress 1 Ready to play', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
