#!/usr/bin/env python3
"""Music volume helper for the BlindsUP countdown screen (Ubuntu desktop).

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
lock = threading.Lock()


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
    with open(STATE, 'w') as f:
        json.dump({'level': level}, f)


def apply_levels():
    """Set every Chromium stream's volume; returns True if music is playing.

    Both Chromiums share one name, so PulseAudio/PipeWire may hand the music's
    lowered volume to a new BlindsUP stream -- hence forcing the rest to 100%.
    """
    with lock:
        level, playing = load_level(), False
        for index, props in parse_streams(pactl('list', 'sink-inputs')):
            kind = classify(props)
            if kind == 'other':
                continue
            playing = playing or kind == 'music'
            try:
                pactl('set-sink-input-volume', index, f'{level if kind == "music" else 100}%')
            except subprocess.CalledProcessError:
                pass  # the stream ended in between
        return playing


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
        elif url.path != '/volume':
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
        if self.allowed():
            self.handle_volume()

    def do_POST(self):
        url = self.allowed()
        if not url:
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
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()


if __name__ == '__main__':
    main()
