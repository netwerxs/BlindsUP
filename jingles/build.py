"""Renders jingles.js in headless Edge and builds jingles.mp3 (needs lameenc)."""
import json, os, subprocess, sys, tempfile, threading, wave
from array import array
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import lameenc

HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
pcm, result, done = {}, {}, threading.Event()

class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        if self.path.startswith('/pcm/'):
            pcm[int(self.path[5:])] = body
        else:
            result[self.path] = body.decode()
            done.set()
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=HERE))
threading.Thread(target=server.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    edge = subprocess.Popen([EDGE, '--headless', '--disable-gpu', '--no-first-run', f'--user-data-dir={tmp}\\edge',
                             f'http://127.0.0.1:{server.server_port}/render.html'])
    ok = done.wait(240)
    edge.kill()
    if not ok or '/done' not in result:
        sys.exit(f'render failed: {result.get("/error", "timed out")}')
    subprocess.run(['pwsh', '-NoProfile', '-File', os.path.join(HERE, 'speak.ps1'), '-Out', tmp], check=True)
    out = bytearray()
    gap = lambda s: bytes(int(44100 * s) * 2)
    for n in range(1, 51):
        with wave.open(os.path.join(tmp, f'say{n}.wav')) as w:
            out += w.readframes(w.getnframes())
        out += gap(0.3) + pcm[n] + gap(1.0)

enc = lameenc.Encoder()
enc.set_bit_rate(128)
enc.set_in_sample_rate(44100)
enc.set_channels(1)
enc.set_quality(2)
with open(os.path.join(HERE, 'jingles.mp3'), 'wb') as f:
    f.write(enc.encode(bytes(out)) + enc.flush())
with open(os.path.join(HERE, 'gains.json'), 'w') as f:
    f.write(result['/done'])
lengths = [len(pcm[n]) / 88200 for n in range(1, 51)]
peaks = [max(map(abs, array('h', pcm[n]))) for n in range(1, 51)]
print(f'{len(pcm)} jingles, {min(lengths):.1f}-{max(lengths):.1f}s each, quietest peak {min(peaks)}, '
      f'total {len(out) / 88200 / 60:.1f} min')
