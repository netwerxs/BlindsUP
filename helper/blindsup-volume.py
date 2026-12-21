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
# Level-change fades (separate from the unused duck): 0 = full, 1 = silent.
fade_pos = fade_target = 0.0
fade_secs = 1.0
fade_wake = threading.Event()
FADE_STEP = 0.1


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
        music = round(level * (1 - (1 - DUCK_FACTOR) * duck_pos) * (1 - fade_pos) ** 2)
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
    if (action == 'next' and not skip_busy.locked() and not align['held']
            and not align['fading'] and fade_pos == 0 and fade_target == 0
            and prop(player, 'PlaybackStatus') == 'Playing'):
        threading.Thread(target=crossfade_next, args=(player,), daemon=True).start()
        return True
    busctl('call', player, '/org/mpris/MediaPlayer2',
           'org.mpris.MediaPlayer2.Player', ACTIONS[action])
    return True


skip_busy = threading.Lock()
SKIP_FADE = 1.0   # the old song fades out, and the new one in, over this long each


def crossfade_next(player):
    """Next song as a fade: one web player can't overlap two songs, so dip and swap."""
    with skip_busy:
        try:
            set_fade(1, SKIP_FADE)
            time.sleep(SKIP_FADE + 0.1)
            busctl('call', player, *PLAYER, 'Next')
            time.sleep(0.4)   # the new stream appears; apply_levels keeps it silent
            set_fade(0, SKIP_FADE)
        except (OSError, subprocess.SubprocessError) as e:
            print('skip:', e, file=sys.stderr)
            set_fade(0, SKIP_FADE)


# Like. MPRIS has no such command, so the extension in the music window (see
# install.sh) asks about once a second: it says whether the song showing is
# liked, and is told when to press YouTube Music's thumbs-up.
LIKE_WAIT = 5.0    # a press not picked up in this long is dropped
EXT_LOST = 5.0     # seconds of silence before the extension counts as gone
like_lock = threading.Lock()
like = {'until': 0.0, 'seen': None, 'status': 'none'}


def request_like():
    """Ask for the current song to be liked; False if the extension isn't there."""
    with like_lock:
        if liked() is None:
            return False
        like['until'] = time.monotonic() + LIKE_WAIT
        return True


def extension_report(status):
    """Note what the music window shows; returns True if it should like the song."""
    with like_lock:
        now = time.monotonic()
        wanted, like['until'] = now < like['until'], 0.0
        like.update(seen=now, status=status)
        return wanted


def liked():
    """True or False for the song showing, None if that can't be known."""
    if like['seen'] is None or time.monotonic() - like['seen'] > EXT_LOST or like['status'] == 'none':
        return None
    return like['status'] == 'LIKE'


def now_playing():
    """Title and artist of the current track, empty strings if there is none."""
    player = find_player()
    info = {}
    if player:
        info = json.loads(busctl('--json=short', 'get-property', player,
                                 '/org/mpris/MediaPlayer2',
                                 'org.mpris.MediaPlayer2.Player', 'Metadata'))['data']
    return {'liked': liked(),
            'title': info.get('xesam:title', {}).get('data', ''),
            'artist': ', '.join(info.get('xesam:artist', {}).get('data', []))}

# Level changes. The page reports the seconds left in the level every 5s, and each
# level starts with a fresh song. Fades move the stream's volume (via pactl); the
# cut at level up is a pause with the volume dropped first, and any next song that
# starts while held is silent.
#  - Over the last 6s of the level whatever is playing fades down to 30%, then is cut
#    off and paused at level up ("hold" on the lock button) so the jingle plays over silence.
#  - 1s after level up, while Santa's video / the jingle is still playing, Next starts a new song at 10%, which fades in over 14s.
PLAYER = ('/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player')
FADE_OUT = 6.0     # the music fades down over the level's last this-many seconds...
FADE_TO = 0.3      # ...to this share of its volume, then is cut off at level up
FADE_POS = 1 - FADE_TO ** 0.5   # the same, as a fade_pos (volume goes with its square)
NEW_START = 0.1    # the next song starts at this share of its volume...
NEW_POS = 1 - NEW_START ** 0.5
FADE_IN = 14.0     # ...and fades in over this long
LOST = 12          # seconds without a report before the page is given up on
AFTER_LEVEL = 1    # the new song starts this long after level up, under the jingle
align_lock = threading.RLock()
align = {'deadline': None, 'seen': 0.0, 'fading': False, 'held': False, 'status': 'none'}


def set_fade(target, seconds):
    """Move the music to silent (1) or full (0) over `seconds`; 0 seconds is at once."""
    global fade_pos, fade_target, fade_secs
    fade_target, fade_secs = target, max(seconds, 0.05)
    if seconds <= 0:
        fade_pos = target
        try:
            apply_levels()
        except (OSError, subprocess.SubprocessError) as e:
            print('fade:', e, file=sys.stderr)
    fade_wake.set()


def fade_worker():
    global fade_pos
    while True:
        fade_wake.wait()
        fade_wake.clear()
        last = time.monotonic()
        while fade_pos != fade_target:
            time.sleep(FADE_STEP)
            now = time.monotonic()
            step, last = (now - last) / fade_secs, now
            if fade_pos < fade_target:
                fade_pos = min(fade_target, fade_pos + step)
            else:
                fade_pos = max(fade_target, fade_pos - step)
            try:
                apply_levels()
            except (OSError, subprocess.SubprocessError) as e:
                print('fade:', e, file=sys.stderr)


def prop(player, name):
    return json.loads(busctl('--json=short', 'get-property', player, *PLAYER, name))['data']


def align_reset(player=None, resume='Play'):
    """Forget the level; if we are holding the music, let it go (Play or Next)."""
    with align_lock:
        if align['held'] and player:
            if resume == 'Next':
                set_fade(NEW_POS, 0)   # the new song starts at NEW_START, not silent
            busctl('call', player, *PLAYER, resume)
            if resume == 'Next':
                time.sleep(1.0)
                if prop(player, 'PlaybackStatus') != 'Playing':
                    busctl('call', player, *PLAYER, 'Play')
        align.update(deadline=None, held=False, fading=False, status='none')
        if fade_pos > 0 or fade_target > 0:
            set_fade(0, FADE_IN)   # whatever is playing now comes back up


def hold_music(player):
    """Pause the (silent) music until the level has changed and the jingle is over."""
    busctl('call', player, *PLAYER, 'Pause')
    align['held'], align['fading'], align['status'] = True, False, 'hold'


def align_step():
    """Look at the music once; returns how long to wait before looking again."""
    with align_lock:
        a = align
        if a['deadline'] is None:
            return 1.0
        now = time.monotonic()
        player = find_player()
        if not player:
            a['status'] = 'none'
            return 2.0
        if now - a['seen'] > LOST and not (a['held'] and a['deadline'] < now):  # the page went away
            align_reset(player)
            return 1.0
        remaining = a['deadline'] - now
        if remaining <= -AFTER_LEVEL:
            align_reset(player, 'Next')   # the jingle is over; a new song fades in
            return 1.0
        if a['held']:
            a['status'] = 'hold'
            return 0.5
        if prop(player, 'PlaybackStatus') != 'Playing':
            if remaining <= 0:
                align_reset(player)       # paused by hand: leave it
            return 1.0
        if remaining <= 0:
            set_fade(1, 0)                # level up: cut it off
            hold_music(player)
            return 0.5
        if remaining <= FADE_OUT:
            if not a['fading']:
                set_fade(FADE_POS, remaining / max(abs(FADE_POS - fade_pos), 0.01))   # reaches FADE_TO at level up, whatever it starts from
                a['fading'], a['status'] = True, 'hold'
            return 0.2
        if a['fading']:                   # the level got longer: bring the music back up
            set_fade(0, FADE_IN)
            a['fading'] = False
        a['status'] = 'none'
        return 1.0


def align_music(remaining):
    """The page's report: seconds left in the level (0 = nothing to align to)."""
    with align_lock:
        if remaining <= 0:
            late = align['deadline'] is not None and time.monotonic() > align['deadline']
            align_reset(find_player(), 'Next' if late else 'Play')
            return {'status': 'none'}
        align['seen'] = time.monotonic()
        if not align['held']:  # a held song waits for its own level change, not the next one's
            align['deadline'] = align['seen'] + remaining
        align_step()
        return {'status': align['status']}


def align_status():
    return {'status': align['status']}


def align_loop():
    while True:
        try:
            wait = align_step()
            if align['deadline'] is not None:  # be there when the fade starts and the level changes
                ahead = align['deadline'] - time.monotonic()
                wait = min(wait, max(0.05, ahead - FADE_OUT if ahead > FADE_OUT else ahead))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
            print('align:', e, file=sys.stderr)
            wait = 2.0
        time.sleep(wait)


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
        if origin in ORIGINS or (self.path.startswith('/ext') and origin):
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
        elif url.path not in ('/volume', '/duck', '/media', '/levels', '/sync', '/like'):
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
        elif url.path == '/sync':
            self.reply(200, align_status())
        elif url.path == '/media':
            try:
                self.reply(200, now_playing())
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
                print('busctl:', e, file=sys.stderr)
                self.reply(500)
        else:
            self.reply(404)

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == '/ext':
            # The extension's own origin; a web page can't send this one.
            if not self.headers.get('Origin', '').startswith('chrome-extension://'):
                self.reply(403)
                return
            status = parse_qs(url.query).get('status', ['none'])[0]
            self.reply(200, {'like': extension_report(status)})
            return
        url = self.allowed()
        if not url:
            return
        if url.path == '/like':
            self.reply(204 if request_like() else 404)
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
    threading.Thread(target=fade_worker, daemon=True).start()
    threading.Thread(target=align_loop, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()


if __name__ == '__main__':
    main()
