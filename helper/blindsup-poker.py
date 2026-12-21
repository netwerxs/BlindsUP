#!/usr/bin/env python3
"""One desktop icon for a poker night (Ubuntu, after install.sh).

  blindsup-poker.py PLAYLIST_ID

Sets the system volume to 100% and BlindsUP's music slider to 45%, opens
BlindsUP Music shuffle-playing the playlist with Autoplay on, then opens BlindsUP. Windows
already open are closed first; a game in progress comes back paused.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

APPS = os.path.expanduser('~/.local/share/applications/')
HELPER = 'http://127.0.0.1:8765'
SLIDER = 45


def run(*args):
    return subprocess.run(args, capture_output=True, text=True)


def helper(path, method='GET'):
    req = urllib.request.Request(HELPER + path, method=method,
                                 headers={'Origin': 'https://netwerxs.github.io'})
    try:
        with urllib.request.urlopen(req, timeout=3) as res:
            return json.loads(res.read() or b'{}')
    except (OSError, ValueError):
        return {}


def command(app):
    with open(APPS + app + '.desktop') as f:
        return re.search(r'^Exec=(.*)$', f.read(), re.M).group(1).split()


def close(app):
    pattern = 'user-data-dir=[^ ]*' + app
    run('pkill', '-f', pattern)
    for _ in range(40):
        if run('pgrep', '-f', pattern).returncode:
            return
        time.sleep(0.25)


def launch(cmd):
    run('systemd-run', '--user', '--collect', *cmd)


def main():
    playlist = sys.argv[1]
    run('pactl', 'set-sink-mute', '@DEFAULT_SINK@', '0')
    run('pactl', 'set-sink-volume', '@DEFAULT_SINK@', '100%')
    helper(f'/volume?level={SLIDER}', 'POST')  # before the music makes a sound

    close('blindsup-timer')
    close('blindsup-music')
    # The extension (install.sh) sees this and does the playlist's "Shuffle play".
    url = f'https://music.youtube.com/#blindsup-shuffle={playlist}'
    music = [a for a in command('blindsup-music') if not a.startswith('--app=')]
    launch(music + ['--autoplay-policy=no-user-gesture-required', '--app=' + url])

    playing = False
    for _ in range(30):
        time.sleep(1)
        playing = helper('/volume').get('playing')
        if playing:
            break
    helper(f'/volume?level={SLIDER}', 'POST')
    launch(command('blindsup-timer'))  # last, so it is the window on top
    if not playing:
        run('notify-send', 'BlindsUP', 'The music did not start by itself: press play in BlindsUP Music.')


if __name__ == '__main__':
    main()
