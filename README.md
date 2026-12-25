# Blinds UP! — Free Poker Blind Timer

A free, no-install poker blinds timer that runs in any browser. Works on phones, tablets, and laptops. No ads, no accounts, no app store.

**[▶ Launch the timer →](https://netwerxs.github.io/BlindsUP/)**

![Blinds UP! poker timer screenshot](screenshot.png)

---

## Features

- **30 blind levels** — 100/200 through 19000/38000, automatically sequenced
- **Alarm** — a warm ascending arpeggio chime synthesized in-browser when blinds go up
- **Countdown ticks** — three wood-clack sounds at the 11-second mark of each level
- **Break screen** — level 5 pauses the countdown with a "Break" overlay for about a minute (tap to skip ahead); you then pick the next level from the menu
- **Adjustable timer** — add or subtract one minute on the fly
- **Control lock** — the timer screen is locked against stray clicks; click the padlock to unlock, and it relocks 15 seconds after you stop
- **One-tap updates** — the **Update** item in the Game menu checks for and installs updates
- **Wall clock** — always visible so you're not hunting for your phone
- **Touch, mouse, and keyboard** — swipe on phones/tablets; click ±zones or use arrow keys on desktop
- **Full screen + landscape lock** — press F11 on desktop; install to home screen on mobile for true full screen and automatic landscape orientation
- **Works offline** — installable PWA with service worker
- **Alarm volume follows the device** — use your hardware volume buttons
- **Music volume slider (Ubuntu desktop, optional)** — turn YouTube Music down under the timer sounds; see below
- **No build step, no backend** — everything lives in one HTML file

## Install as an app (recommended for iPad)

Blinds UP works best when installed to your home screen. You get:

- **Landscape lock** — screen stays horizontal automatically
- **Full screen** — no browser chrome in the way
- **Works offline** — no Wi-Fi needed at the table

**iPad / iPhone — Safari:**

1. Open **[https://netwerxs.github.io/BlindsUP/](https://netwerxs.github.io/BlindsUP/)** in Safari
2. Tap the **Share** button (box with arrow pointing up) in the toolbar
3. Scroll down and tap **Add to Home Screen**
4. Tap **Add** in the top-right corner
5. Open the app from your home screen — it launches full screen in landscape

> Safari is required on iOS/iPadOS. Chrome and Firefox on iPhone/iPad do not support PWA installation.

**Android — Chrome:**

1. Open the site in Chrome
2. Tap the three-dot menu → **Add to Home screen**
3. Tap **Add**

**Windows / Mac — Chrome or Edge:**

Click the install icon (⊕) in the address bar, or go to the browser menu → **Install Blinds UP**.

---

## Music volume slider (Ubuntu desktop)

A web page can't change another app's volume, so this needs a small local helper. In a copy of this repository, run:

```
sh helper/install.sh
```

Then open **BlindsUP Music** from the app menu, sign in to YouTube Music, and press **Update** in BlindsUP's Game menu. A slider with play/pause, next and like (adds the song to Liked Music) buttons appears on the left of the countdown, with the song title along the bottom, and at Christmas (December 13–24, when the countdown screen gets lights and snow) the lights follow it, one colour each from deep bass (red) to treble (pink). Leave the system volume up and use the slider to set the music. YouTube Music's own volume slider is held at 100% (by a small extension the installer adds to BlindsUP Music; close and reopen that window after installing). Around a level change the music fades down to 30% (from 6 seconds before until 3 seconds after), then skips to a new song that fades in over 14 seconds. If Chromium asks whether BlindsUP may access apps on this device, allow it.

Music must play in **BlindsUP Music** (its own Chromium profile), not the old YouTube Music app. `~/.local/bin/blindsup-volume.py --list` shows which audio stream the helper treats as music.

---

## Blind Schedule

| Levels | Blinds | Increment | Duration |
|--------|--------|-----------|----------|
| 1–5 | 100/200 → 500/1000 | +100/+200 per level | 15 min each |
| — | Break | — | Timer stops; restart manually from the menu |
| 6–10 | 600/1200 → 1000/2000 | +100/+200 per level | 10 min each |
| 11–13 | 1500/3000 → 2500/5000 | +500/+1000 per level | 10 min each |
| 14–30 | 3000/6000 → 19000/38000 | +1000/+2000 per level | 10 min each |

On the timer screen the blind pair auto-shrinks to fit when a wide value (e.g. `19000 / 38000`) would overflow.

## Controls

| Action | Touch | Mouse | Keyboard |
|--------|-------|-------|----------|
| Go up one blind level | Swipe right on blinds | Click right half of blinds | ↑ |
| Go down one blind level | Swipe left on blinds | Click left half of blinds | ↓ |
| Add 1 minute | Swipe left on timer | Click right half of timer | ← |
| Subtract 1 minute | Swipe right on timer | Click left half of timer | → |
| Pause / Resume | Tap Pause | Click Pause | — |
| Full screen | Add to home screen | F11 | — |
| Return to menu | Hold Esc 3 seconds | Hold Esc 3 seconds | — |

## Running locally

No build step. Just open the file:

```
open index.html
```

Or serve it for PWA/service-worker support:

```
npx serve .
# or
python -m http.server
```

## How it works

Everything is in `index.html` — HTML, CSS, and vanilla JavaScript. No frameworks, no bundler, no server. Audio is synthesized with the Web Audio API. The timer uses wall-clock math (`Date.now()`) rather than accumulated intervals, so it stays accurate even when the tab is throttled.

## License

MIT
