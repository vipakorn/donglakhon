# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

"ผีละครพาชิม": a Thai-language, phone-first guide and stamp-collecting game for the Dong Lakhon community culture market (ตำบลดงละคร, Nakhon Nayok). Visitors scan printed QR signs around the market. Each sign opens a short story page and gives them a stamp, and 5 stamps (`NEED`) earn a souvenir. It is currently hosted on GitHub Pages at `https://vipakorn.github.io/donglakhon/`, but nothing in the code depends on that host.

All user-facing text is Thai. Keep new copy short, plain and in the same voice: the narrator is the ghost "ผีละคร".

## Running

The site has no build step and no test suite. It is a single static `index.html` plus `audio/*.mp3`. Serve it over HTTP, not `file://`: audio playback and the camera scanner need http(s) or localhost.

```
python -m http.server 8080 --bind 127.0.0.1   # then open http://127.0.0.1:8080/#laplae
```

There is no JS toolchain and no Node. To check that the script still runs after an edit, render a page headless and grep the output:

```
msedge --headless=new --disable-gpu --virtual-time-budget=3000 --dump-dom "http://127.0.0.1:8080/#laplae"
```

## Architecture (all in index.html)

- **Content first, app second.** The first `<script>` holds only data:
  - `SHOPS`: the 6 stamp spots, in order.
  - `NEED`: how many stamps earn the souvenir (5).
  - `PAGES`: every page, keyed by id. A page has `kind` (`shop` | `story`), `icon`, `kicker`, `title`, `story[]` paragraphs and `facts[]` pairs. Shop pages also have a `sign` (the name printed on the QR sign). A page may also have `photos`, `actions`, `mood` and `narration`.
  - `BASE_URL`: derived at runtime from `location` (the page's own URL, minus hash, query and `index.html`), so the site works on any host or subpath without edits.

  Content edits normally touch only `PAGES`. The header comment says `sample:true` marks placeholder data that is waiting for real shop data.
- **The second `<script>`** is an IIFE app: icons, a `localStorage` wrapper (`plk-stamps`, `plk-fs` font size), speech, views and a hash router (`render()` on `hashchange`).
- **Routes:**
  - `#home`: the home page.
  - `#<pageId>`: a content page.
  - `#stamps`: the visitor's stamp card.
  - `#team`: printable QR signs and staff instructions. The QR codes are drawn when the page opens (`drawTeamQRs`), with qrcode-generator lazy-loaded from a CDN, and encode `qrUrl(id)` from the current `BASE_URL`. The page shows a warning when it is opened over a non-https or localhost URL, because QR codes printed from there would be useless. Signs that are already printed keep pointing at whatever host they were printed from.
  - `#s-<shop>`: the stamp-granting URL encoded in each sign. It adds the stamp, then `location.replace`s to `#<shop>`.

  Opening a shop page directly never grants a stamp.
- **In-page QR scanner:** uses `BarcodeDetector` when available, and otherwise lazy-loads jsQR from a CDN (iPhone). It only accepts `#s-<shop>` URLs and explains when someone scans the entrance sign or a foreign QR.
- **Read-aloud ("ฟังผีละครอ่าน"):** `speak(id)` first plays `audio/<id>.mp3`. If that file is missing, it falls back to Web Speech: it prefers female Thai voices and speaks short segments with pauses. A page's `narration` array (strings, plus numbers for pauses in ms) and its `mood` (`rate`/`pitch`) control the pacing for both paths.

## Narration audio

`audio/<id>.mp3` is generated from `PAGES`, using Microsoft Premwadee Neural (female) through edge-tts. Regenerate the audio for any page whose `story`, `title` or `narration` you change, or its recording will no longer match the text:

```
pip install edge-tts imageio-ffmpeg
python tools/make_audio.py jackfruit laplae   # specific pages; no args = all pages
```

- **How it reads the text:** `tools/make_audio.py` extracts `PAGES` by loading it in headless Edge, then synthesizes per segment and joins the pieces with silences through bundled ffmpeg.
- **Speed per page:** `RATES` sets each page's reading speed (story pages read slower).
- **Rejected requests:** the edge-tts service deterministically rejects some text+rate+pitch combinations. The script works around this by nudging rate and pitch slightly, then by splitting the segment.
- **Cache:** segments are cached in `tools/.tts-cache/` (gitignored), so reruns only fetch what changed.
