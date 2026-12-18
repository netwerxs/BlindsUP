#!/usr/bin/env python3
"""Music volume, play/pause/next and track title helper for the BlindsUP countdown screen (Ubuntu desktop).

A web page can't touch another app's volume, so this listens on 127.0.0.1 and
runs pactl for it. "Music" is any audio stream from a Chromium started with the
blindsup-music profile; every other Chromium stream (BlindsUP) is held at 100%.

  blindsup-volume.py          serve
  blindsup-volume.py --list   show the audio streams and which one is music
"""
import array
import json
import math
import os
import re
import select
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
RATE, BLOCK = 16000, 1024  # light levels: samples a second, samples per look
# The middle of each of the five ranges, deep bass to high treble (Hz).
CENTRES = (70, 250, 650, 1600, 5000)
DUCK_FACTOR = 0.6  # ducked music plays at 60% of the slider's level
FADE_DOWN, FADE_UP, STEP = 5.0, 8.0, 0.25
lock = threading.Lock()
duck_wake = threading.Event()
duck_until = 0.0  # time.monotonic() at which the music starts coming back
duck_pos = 0.0    # 0 = the slider's level, 1 = fully ducked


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
        music = round(level * (1 - (1 - DUCK_FACTOR) * duck_pos))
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

# Song/level alignment: the song playing when a level ends should end with it.
# The page reports the seconds left every 5s; a slightly faster playback rate
# (up to MAX_RATE) closes a small gap, and one jump forward closes a big one.
PLAYER = ('/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player')
MAX_RATE, AIM_RATE = 1.04, 1.02
MAX_JUMP = 0.6        # never skip more than this share of what is left of the song
HOLD_BELOW = 8        # too close to the end to correct
align_lock = threading.Lock()
align = {'key': None, 'jumped': False, 'rate': 1.0, 'rate_ok': None, 'seen': 0.0}


def prop(player, name):
    return json.loads(busctl('--json=short', 'get-property', player, *PLAYER, name))['data']


def set_rate(player, rate):
    """True if the player took it (Chromium may refuse)."""
    try:
        busctl('set-property', player, *PLAYER, 'Rate', 'd', f'{rate:.4f}')
    except (OSError, subprocess.SubprocessError):
        align['rate_ok'] = False
        return False
    align['rate'], align['rate_ok'] = rate, True
    return True


def align_music(remaining):
    """Speed up or skip ahead so the song ends in `remaining` seconds; 0 = normal speed."""
    with align_lock:
        align['seen'] = time.monotonic()
        player = find_player()
        if not player:
            return {'state': 'no player'}
        if remaining <= 0:
            if align['rate'] != 1.0:
                set_rate(player, 1.0)
            return {'state': 'normal'}
        if prop(player, 'PlaybackStatus') != 'Playing':
            return {'state': 'not playing'}
        meta = prop(player, 'Metadata')
        length = meta.get('mpris:length', {}).get('data', 0) / 1e6
        pos = prop(player, 'Position') / 1e6
        if length <= 0:
            return {'state': 'no length'}
        key = (meta.get('xesam:title', {}).get('data', ''), round(length))
        if key != align['key']:
            align['key'], align['jumped'] = key, False
        if align['rate_ok'] is None:  # Chromium reports a 1.0-1.0 range and ignores Rate
            try:
                align['rate_ok'] = prop(player, 'MaximumRate') >= MAX_RATE
            except (OSError, subprocess.SubprocessError, ValueError, KeyError):
                align['rate_ok'] = False
        left = length - pos  # seconds of song, at normal speed
        if remaining < HOLD_BELOW:
            return {'state': 'hold'}
        need = left / remaining
        if need <= 1.0:  # the song ends first, the next one is not ours to fit
            if align['rate'] != 1.0:
                set_rate(player, 1.0)
            return {'state': 'ends early', 'rate': 1.0}
        jump = 0.0
        if not align['jumped']:
            # Rate can only cover so much; with no rate control, jump the whole gap.
            if align['rate_ok'] is False:
                jump = left - remaining
            elif need > MAX_RATE:
                jump = left - remaining * AIM_RATE
            jump = min(jump, left * MAX_JUMP)
            if jump >= 2.0:
                # Absolute: Chromium ignores the relative Seek.
                busctl('call', player, *PLAYER, 'SetPosition', 'ox',
                       meta['mpris:trackid']['data'], str(int((pos + jump) * 1e6)))
                align['jumped'] = True
                left -= jump
                need = left / remaining
        rate = 1.0 if align['rate_ok'] is False else max(1.0, min(need, MAX_RATE))
        if abs(rate - align['rate']) > 0.002:
            set_rate(player, rate)
        return {'state': 'aligned', 'rate': align['rate'], 'jumped': round(jump)}


def align_watch():
    """Normal speed again if the page stops reporting (paused, closed, level over)."""
    while True:
        time.sleep(2)
        if align['rate'] != 1.0 and time.monotonic() - align['seen'] > 8:
            try:
                with align_lock:
                    player = find_player()
                    if player:
                        set_rate(player, 1.0)
                    align['rate'] = 1.0
            except (OSError, subprocess.SubprocessError, ValueError) as e:
                print('align:', e, file=sys.stderr)


def duck(seconds):
    """Duck the music for this many seconds from now; 0 brings it back."""
    global duck_until
    duck_until = time.monotonic() + seconds
    duck_wake.set()


def fade_step(elapsed):
    """Move on by the last `elapsed` seconds; returns False once back to normal."""
    global duck_pos
    now = time.monotonic()
    # The part of that time before duck_until fades down, the rest fades up.
    down = max(0.0, min(elapsed, duck_until - (now - elapsed)))
    pos = min(1.0, duck_pos + down / FADE_DOWN)
    pos = max(0.0, pos - (elapsed - down) / FADE_UP)
    if pos != duck_pos:
        duck_pos = pos
        try:
            apply_levels()
        except (OSError, subprocess.SubprocessError) as e:
            print('fade:', e, file=sys.stderr)
    return now < duck_until or duck_pos > 0


def fader():
    while True:
        duck_wake.wait()
        duck_wake.clear()
        last, busy = time.monotonic(), True
        while busy:
            time.sleep(STEP)
            # Timed by the clock: the pactl calls take time on top of the sleep.
            now = time.monotonic()
            busy, last = fade_step(now - last), now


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


class Bands:
    """How loud each of five frequency ranges is, 0-100 against its own recent peak."""

    def __init__(self):
        # One band-pass filter (standard biquad) per range.
        self.coef, self.state = [], [[0.0] * 4 for _ in CENTRES]
        for f in CENTRES:
            w = 2 * math.pi * f / RATE
            alpha = math.sin(w) / (2 * 1.4)
            self.coef.append((alpha / (1 + alpha), -2 * math.cos(w) / (1 + alpha),
                              (1 - alpha) / (1 + alpha)))
        self.peak = [1.0] * 5

    def hear(self, samples):
        """The five levels for this stretch of sound, or None if it's silent."""
        total = [0.0] * 5
        for i, (b0, a1, a2) in enumerate(self.coef):
            x1, x2, y1, y2 = self.state[i]
            acc = 0.0
            for x in samples:
                y = b0 * (x - x2) - a1 * y1 - a2 * y2
                x2, x1, y2, y1 = x1, x, y1, y
                acc += y * y
            self.state[i] = [x1, x2, y1, y2]
            total[i] = acc
        loud = [math.sqrt(t / len(samples)) for t in total]
        if max(loud) < 30:
            return None
        levels = []
        for i, value in enumerate(loud):
            # The peak sags slowly, so a quiet song still fills the range.
            self.peak[i] = max(value, self.peak[i] * 0.97, 100.0)
            levels.append(round(100 * value / self.peak[i]))
        return levels


def music_stream():
    """The sound server's index for the music's stream, or None."""
    for index, props in parse_streams(pactl('list', 'sink-inputs')):
        if classify(props) == 'music':
            return index
    return None


def send_levels(out):
    """Listen to the music alone and write its five levels until the page goes."""
    proc = index = None
    bands, pending = Bands(), b''
    checked = pinged = 0.0
    try:
        while True:
            now = time.monotonic()
            if now - checked > 2:  # a new track can mean a new stream
                checked, found = now, music_stream()
                if found != index or (proc and proc.poll() is not None):
                    if proc:
                        proc.kill()
                        proc.wait()
                    index, proc, pending = found, None, b''
                    if index is not None:
                        proc = subprocess.Popen(
                            ['parec', f'--monitor-stream={index}', '--format=s16le',
                             f'--rate={RATE}', '--channels=1', '--latency-msec=30', '--raw'],
                            stdout=subprocess.PIPE, bufsize=0)
            if now - pinged > 1:  # also how a closed page is noticed
                pinged = now
                out.write(b': ping\n\n')
                out.flush()
            if not proc:
                time.sleep(0.5)
            elif select.select([proc.stdout], [], [], 0.5)[0]:
                pending += os.read(proc.stdout.fileno(), BLOCK * 2)
                while len(pending) >= BLOCK * 2:
                    block, pending = pending[:BLOCK * 2], pending[BLOCK * 2:]
                    levels = bands.hear(array.array('h', block))
                    if levels:
                        out.write(f'data: {",".join(map(str, levels))}\n\n'.encode())
                        out.flush()
    finally:
        if proc:
            proc.kill()
            proc.wait()


class Handler(BaseHTTPRequestHandler):
    def stream_levels(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', self.headers.get('Origin'))
        self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        try:
            send_levels(self.wfile)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (OSError, subprocess.SubprocessError) as e:
            print('levels:', e, file=sys.stderr)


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
        elif url.path not in ('/volume', '/duck', '/media', '/levels', '/sync'):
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
        elif url.path == '/levels':
            self.stream_levels()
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
        if url.path == '/sync':
            remaining = parse_qs(url.query).get('remaining', [''])[0]
            if not remaining.isdecimal() or int(remaining) > 7200:
                self.reply(400)
                return
            try:
                self.reply(200, align_music(int(remaining)))
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
                print('align:', e, file=sys.stderr)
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
    threading.Thread(target=align_watch, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()


if __name__ == '__main__':
    main()
