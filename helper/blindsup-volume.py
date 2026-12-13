#!/usr/bin/env python3
"""Music volume, play/pause/next and track title helper for the BlindsUP countdown screen (Ubuntu desktop).

A web page can't touch another app's volume, so this listens on 127.0.0.1 and
runs pactl for it. "Music" is any audio stream from a Chromium started with the
blindsup-music profile; every other Chromium stream (BlindsUP) is held at 100%.

  blindsup-volume.py          serve
  blindsup-volume.py --list   show the audio streams and which one is music
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8765
MARKER = 'blindsup-music'
ORIGINS = os.environ.get('BLINDSUP_ORIGINS', 'https://netwerxs.github.io').split()
STATE = os.path.expanduser('~/.config/blindsup-volume.json')
DUCK_LEVEL, FADE_DOWN, FADE_UP, STEP = 5, 6.0, 6.0, 0.25
CLACK_SEC = 1.6   # the three wood clacks, at half volume
lock = threading.Lock()
duck_wake = threading.Event()
duck_until = 0.0  # time.monotonic() at which the music starts coming back
duck_pos = 0.0    # 0 = the slider's level, 1 = fully ducked
clack_until = 0.0


def pactl(*args):
    env = dict(os.environ, LC_ALL='C')
    return subprocess.run(['pactl', *args], env=env, check=True,
                          capture_output=True, text=True, timeout=5).stdout


def parse_streams(text):
    streams = []
    for block in re.split(r'^Sink Input #', text, flags=re.M)[1:]:
        props = dict(re.findall(r'^\s+([\w.\-]+) = "(.*)"\s*$', block, flags=re.M))
        streams.append((block.split('\n', 1)[0].strip(), props))
    return streams


def from_music_profile(pid):
    """True if the process or any parent was started with the music profile."""
    while pid > 1:
        try:
            with open(f'/proc/{pid}/cmdline', 'rb') as f:
                if MARKER.encode() in f.read():
                    return True
            with open(f'/proc/{pid}/stat') as f:
                pid = int(f.read().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
    return False


def classify(props):
    pid = props.get('pipewire.sec.pid') or props.get('application.process.id') or ''
    if pid.isdigit() and from_music_profile(int(pid)):
        return 'music'
    name = props.get('application.process.binary', '') + props.get('application.name', '')
    return 'browser' if 'chrom' in name.lower() else 'other'


def load_level():
    try:
        with open(STATE) as f:
            return max(0, min(100, int(json.load(f)['level'])))
    except (OSError, ValueError, KeyError, TypeError):
        return 100


def save_level(level):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    # Replaced in one step: the fader may be reading it at the same moment.
    with open(STATE + '.tmp', 'w') as f:
        json.dump({'level': level}, f)
    os.replace(STATE + '.tmp', STATE)


def apply_levels():
    """Set every Chromium stream's volume; returns True if music is playing.

    Both Chromiums share one name, so PulseAudio/PipeWire may hand the music's
    lowered volume to a new BlindsUP stream -- hence forcing the rest to 100%.
    """
    with lock:
        level, playing = load_level(), False
        music = level + (min(level, DUCK_LEVEL) - level) * duck_pos
        music = round(music / 2 if time.monotonic() < clack_until else music)
        streams = [(classify(props), index)
                   for index, props in parse_streams(pactl('list', 'sink-inputs'))]
        # Music first, so the last volume the sound server remembers for
        # "Chromium" is 100% and not the music's.
        for kind, index in sorted(streams, key=lambda s: s[0] != 'music'):
            if kind == 'other':
                continue
            playing = playing or kind == 'music'
            try:
                pactl('set-sink-input-volume', index, f'{music if kind == "music" else 100}%')
            except subprocess.CalledProcessError:
                pass  # the stream ended in between
        return playing


ACTIONS = {'playpause': 'PlayPause', 'next': 'Next'}


def busctl(*args):
    return subprocess.run(['busctl', '--user', *args], check=True,
                          capture_output=True, encoding='utf-8', timeout=5).stdout


def find_player():
    """The music window's media player name, or None."""
    for line in busctl('list', '--no-legend').splitlines():
        fields = line.split()
        if (len(fields) > 1 and fields[0].startswith('org.mpris.MediaPlayer2.')
                and fields[1].isdigit() and from_music_profile(int(fields[1]))):
            return fields[0]
    return None


def media(action):
    """Send a media key to the music window only; False if it has no player."""
    player = find_player()
    if not player:
        return False
    busctl('call', player, '/org/mpris/MediaPlayer2',
           'org.mpris.MediaPlayer2.Player', ACTIONS[action])
    return True


def now_playing():
    """Title and artist of the current track, empty strings if there is none."""
    player = find_player()
    info = {}
    if player:
        info = json.loads(busctl('--json=short', 'get-property', player,
                                 '/org/mpris/MediaPlayer2',
                                 'org.mpris.MediaPlayer2.Player', 'Metadata'))['data']
    return {'title': info.get('xesam:title', {}).get('data', ''),
            'artist': ', '.join(info.get('xesam:artist', {}).get('data', []))}


def duck(seconds):
    """Duck the music for this many seconds from now; 0 brings it back."""
    global duck_until
    duck_until = time.monotonic() + seconds
    duck_wake.set()


def clack():
    """Halve the music at once while the wood clacks play."""
    global clack_until
    clack_until = time.monotonic() + CLACK_SEC
    apply_levels()
    restore = threading.Timer(CLACK_SEC + 0.05, apply_levels)
    restore.daemon = True
    restore.start()


def fade_step(elapsed):
    """Move towards ducked or normal; returns False once back to normal."""
    global duck_pos
    ducking = time.monotonic() < duck_until
    change = elapsed / FADE_DOWN if ducking else -elapsed / FADE_UP
    pos = max(0.0, min(1.0, duck_pos + change))
    if pos != duck_pos:
        duck_pos = pos
        try:
            apply_levels()
        except (OSError, subprocess.SubprocessError) as e:
            print('fade:', e, file=sys.stderr)
    return ducking or duck_pos > 0


def fader():
    while True:
        duck_wake.wait()
        duck_wake.clear()
        while fade_step(STEP):
            time.sleep(STEP)


def watch():
    """Re-apply whenever a stream appears (next track, level-up alarm)."""
    while True:
        try:
            env = dict(os.environ, LC_ALL='C')
            with subprocess.Popen(['pactl', 'subscribe'], env=env,
                                  stdout=subprocess.PIPE, text=True) as proc:
                apply_levels()
                for line in proc.stdout:
                    if "'new' on sink-input" in line:
                        apply_levels()
        except (OSError, subprocess.SubprocessError) as e:
            print('watch:', e, file=sys.stderr)
        time.sleep(3)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body=None):
        data = json.dumps(body).encode() if body is not None else b''
        self.send_response(code)
        origin = self.headers.get('Origin')
        if origin in ORIGINS:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Allow-Private-Network', 'true')
            self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        url = urlparse(self.path)
        if self.headers.get('Origin') not in ORIGINS:
            self.reply(403)
        elif url.path not in ('/volume', '/duck', '/media', '/clack'):
            self.reply(404)
        else:
            return url
        return None

    def handle_volume(self, level=None):
        try:
            if level is not None:
                save_level(level)
            playing = apply_levels()
        except (OSError, subprocess.SubprocessError) as e:
            print('pactl:', e, file=sys.stderr)
            self.reply(500)
            return
        self.reply(200, {'level': load_level(), 'playing': playing})

    def do_OPTIONS(self):
        if self.allowed():
            self.reply(204)

    def do_GET(self):
        url = self.allowed()
        if not url:
            return
        if url.path == '/volume':
            self.handle_volume()
        elif url.path == '/media':
            try:
                self.reply(200, now_playing())
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
                print('busctl:', e, file=sys.stderr)
                self.reply(500)
        else:
            self.reply(404)

    def do_POST(self):
        url = self.allowed()
        if not url:
            return
        if url.path == '/clack':
            try:
                clack()
                self.reply(204)
            except (OSError, subprocess.SubprocessError) as e:
                print('pactl:', e, file=sys.stderr)
                self.reply(500)
            return
        if url.path == '/media':
            action = parse_qs(url.query).get('action', [''])[0]
            if action not in ACTIONS:
                self.reply(400)
                return
            try:
                self.reply(204 if media(action) else 404)
            except (OSError, subprocess.SubprocessError) as e:
                print('busctl:', e, file=sys.stderr)
                self.reply(500)
            return
        if url.path == '/duck':
            seconds = parse_qs(url.query).get('seconds', [''])[0]
            if not seconds.isdecimal() or int(seconds) > 60:
                self.reply(400)
                return
            duck(int(seconds))
            self.reply(204)
            return
        value = parse_qs(url.query).get('level', [''])[0]
        if not value.isdecimal() or int(value) > 100:
            self.reply(400)
            return
        self.handle_volume(int(value))

    def log_message(self, *args):
        pass


def main():
    if '--list' in sys.argv:
        for index, props in parse_streams(pactl('list', 'sink-inputs')):
            print(index, classify(props), props.get('application.name'),
                  props.get('application.process.binary'), props.get('media.name'))
        return
    threading.Thread(target=watch, daemon=True).start()
    threading.Thread(target=fader, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()


if __name__ == '__main__':
    main()
