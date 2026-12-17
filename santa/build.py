"""Builds santa.mp4: Santa bellows the blinds announcement, then rings a bell.

Needs: pip install pillow imageio-ffmpeg piper-tts
Usage: python build.py [voice] [output.mp4]
The voice (a Piper model, see VOICES) is downloaded to ~/.cache/piper.
"""
import array, math, os, random, subprocess, sys, tempfile, wave
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

FF = imageio_ffmpeg.get_ffmpeg_exe()
HERE = os.path.dirname(os.path.abspath(__file__))
RATE, FPS, W, H = 44100, 25, 1280, 720
# (spoken text, caption, pause after in seconds)
LINES = [("Hoe!", "HO!", 0.12), ("Hoe!", "HO! HO!", 0.12), ("Hoe!", "HO! HO! HO!", 0.35),
         ("Merry Christmas!", "MERRY CHRISTMAS!", 0.35), ("The blinds are up!", "THE BLINDS ARE UP!", 0.5)]
BELL_SECS = 3.6
VOICES = ["en_US-ryan-high", "en_US-joe-medium", "en_GB-alan-medium", "en_GB-northern_english_male-medium"]
VOICE = sys.argv[1] if len(sys.argv) > 1 else VOICES[0]
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "santa.mp4")
MODELS = os.path.join(os.path.expanduser("~"), ".cache", "piper")


def read(path):
    with wave.open(path) as w:
        return [s / 32768 for s in array.array("h", w.readframes(w.getnframes()))]


def speak(text, tmp, n):
    raw, deep = os.path.join(tmp, f"r{n}.wav"), os.path.join(tmp, f"d{n}.wav")
    model = os.path.join(MODELS, VOICE + ".onnx")
    if not os.path.exists(model):
        os.makedirs(MODELS, exist_ok=True)
        subprocess.run([sys.executable, "-I", "-m", "piper.download_voices",
                        "--download-dir", MODELS, VOICE], check=True)
    subprocess.run([sys.executable, "-I", "-m", "piper", "-m", model, "--length-scale", "1.15",
                    "-f", raw], input=text, text=True, check=True, capture_output=True)
    # A little deeper and fuller, like a big man calling across a room.
    subprocess.run([FF, "-v", "error", "-y", "-i", raw, "-af",
        f"aresample={RATE},asetrate={int(RATE*0.86)},aresample={RATE},atempo=1.08,"
        "bass=g=5,aecho=0.8:0.7:40:0.15", "-ac", "1", "-c:a", "pcm_s16le", deep], check=True)
    s = read(deep)
    loud = [i for i, v in enumerate(s) if abs(v) > 0.015]
    s = s[loud[0]:loud[-1] + 1]
    peak = max(map(abs, s))
    return [v * 0.95 / peak for v in s]


def bell(secs):
    out = [0.0] * int(secs * RATE)
    partials = [(1, 1.0, 5), (2.0, 0.6, 7), (2.76, 0.45, 9), (5.4, 0.25, 14), (8.9, 0.1, 20)]
    t, k = 0.0, 0
    while t < secs - 0.5:
        start, f = int(t * RATE), 880 if k % 2 == 0 else 893
        for i in range(min(int(1.1 * RATE), len(out) - start)):
            x = i / RATE
            out[start + i] += sum(a * math.exp(-d * x) * math.sin(6.2832 * f * m * x)
                                  for m, a, d in partials) * min(1, x / 0.002)
        t += 0.19
        k += 1
    peak = max(map(abs, out))
    fade = int(0.3 * RATE)
    return [v * 0.8 / peak * min(1, (len(out) - i) / fade) for i, v in enumerate(out)]


def soundtrack(tmp):
    audio, spans = [0.0] * int(0.4 * RATE), []
    for n, (text, caption, pause) in enumerate(LINES):
        s = speak(text, tmp, n)
        spans.append((len(audio) / RATE, caption))
        audio += s + [0.0] * int(pause * RATE)
    bell_at = len(audio) / RATE
    audio += bell(BELL_SECS) + [0.0] * int(0.4 * RATE)
    return audio, spans, bell_at


random.seed(7)
FLAKES = [(random.uniform(0, W), random.uniform(0, H), random.uniform(2, 5), random.uniform(30, 90))
          for _ in range(130)]
RED, DARKRED, WHITE, SKIN, BLACK, GOLD = "#c8161d", "#8e0f14", "#f7f5ef", "#f0b99a", "#1a1414", "#f2b824"


def font(size):
    return ImageFont.truetype("arialbd.ttf", size)


def puff(d, x, y, r, fill=WHITE):
    d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def frame(t, mouth, caption, ringing):
    im = Image.new("RGB", (W, H), "#0d1b3d")
    d = ImageDraw.Draw(im)
    puff(d, 1100, 120, 62, "#f4efc8")
    for x, y, r, v in FLAKES:
        puff(d, (x + 14 * math.sin(t + y)) % W, (y + v * t) % H, r, "#cfd8f0")
    d.ellipse((-300, 620, 1600, 1100), fill="#e8eefc")
    bob = -12 * mouth
    cx, cy = 560, 330 + bob
    # body, belt
    d.ellipse((cx - 270, cy + 80, cx + 270, cy + 620), fill=RED)
    d.rectangle((cx - 28, cy + 150, cx + 28, H), fill=WHITE)
    d.rectangle((cx - 262, cy + 300, cx + 262, cy + 350), fill=BLACK)
    d.rounded_rectangle((cx - 45, cy + 290, cx + 45, cy + 362), 8, outline=GOLD, width=13)
    # other arm
    d.line((cx - 200, cy + 170, cx - 285, cy + 300), fill=DARKRED, width=90)
    puff(d, cx - 290, cy + 315, 48, BLACK)
    # beard
    for a in range(0, 181, 15):
        r = math.radians(a)
        puff(d, cx + 160 * math.cos(r), cy + 60 + 175 * math.sin(r), 46)
    d.ellipse((cx - 165, cy - 30, cx + 165, cy + 230), fill=WHITE)
    # face
    d.ellipse((cx - 115, cy - 135, cx + 115, cy + 75), fill=SKIN)
    for s in (-1, 1):
        d.arc((cx + s * 55 - 25, cy - 62, cx + s * 55 + 25, cy - 22), 190, 350, fill=BLACK, width=9)
        d.line((cx + s * 25, cy - 74, cx + s * 90, cy - 80), fill=WHITE, width=17)
        puff(d, cx + s * 82, cy + 3, 24, "#e8817c")
    # mouth, mustache, nose
    o = 8 + 78 * mouth
    d.ellipse((cx - 52, cy + 62, cx + 52, cy + 62 + o), fill="#4a0d12")
    if mouth > 0.3:
        d.ellipse((cx - 30, cy + 62 + o * 0.6, cx + 30, cy + 58 + o), fill="#c4545a")
    for s in (-1, 1):
        for i in range(6):
            puff(d, cx + s * (20 + 24 * i), cy + 52 - 3 * i * i + 2 * i, 30 - 3.4 * i)
    puff(d, cx, cy + 30, 31, "#e2736b")
    # hat
    d.polygon((cx - 135, cy - 105, cx - 40, cy - 265, cx + 85, cy - 270, cx + 135, cy - 105), fill=RED)
    d.polygon((cx + 30, cy - 270, cx + 90, cy - 272, cx + 235, cy - 130, cx + 190, cy - 115), fill=RED)
    d.rounded_rectangle((cx - 148, cy - 135, cx + 148, cy - 82), 26, fill=WHITE)
    puff(d, cx + 220, cy - 108, 37)
    # bell arm: raised, swinging while ringing
    swing = math.sin(t * math.tau * 2.63) if ringing else 0
    hx, hy = cx + 355 + 35 * swing, cy - 5 if ringing else cy + 240
    d.line((cx + 195, cy + 175, hx, hy + 25), fill=DARKRED, width=88)
    a = 0.55 * swing
    def rot(x, y):
        return (hx + x * math.cos(a) - y * math.sin(a), hy + x * math.sin(a) + y * math.cos(a))
    d.line((rot(0, 0), rot(0, -55)), fill="#6b4020", width=22)
    d.polygon([rot(x, y) for x, y in ((-24, -165), (24, -165), (42, -140), (52, -90), (78, -55),
                                      (-78, -55), (-52, -90), (-42, -140))], fill=GOLD, outline="#8a6410")
    puff(d, *rot(-30 * swing, -48), 14, "#8a6410")
    puff(d, hx, hy + 8, 44, BLACK)
    if ringing:
        bx, by = rot(0, -105)
        for s in (-1, 1):
            for r in (110, 145):
                d.arc((bx - r, by - r, bx + r, by + r), 90 - s * 90 - 28, 90 - s * 90 + 28,
                      fill=GOLD, width=8)
    if caption:
        size = 80
        while font(size).getlength(caption) > W - 80:
            size -= 4
        d.text((W / 2, H - 62), caption, font=font(size), fill=GOLD, anchor="mm",
               stroke_width=8, stroke_fill=BLACK)
    return im


def main():
    with tempfile.TemporaryDirectory() as tmp:
        audio, spans, bell_at = soundtrack(tmp)
        wav = os.path.join(tmp, "a.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
            w.writeframes(array.array("h", (int(v * 32767) for v in audio)).tobytes())
        enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
            "-shortest", OUT], stdin=subprocess.PIPE)
        step = RATE // FPS
        for f in range(len(audio) // step):
            t = f / FPS
            chunk = audio[f * step:(f + 1) * step]
            mouth = 0 if t >= bell_at else min(1, math.sqrt(sum(v * v for v in chunk) / len(chunk)) * 3.5)
            caption = ""
            for start, text in spans:
                if t >= start:
                    caption = text
            ringing = bell_at <= t < bell_at + BELL_SECS - 0.3
            enc.stdin.write(frame(t, mouth, caption, ringing).tobytes())
        enc.stdin.close()
        if enc.wait():
            raise SystemExit("ffmpeg failed")
    print(f"{OUT}: {len(audio)/RATE:.1f}s, bell from {bell_at:.1f}s")


main()
