# Video demo Refusal Court — status FINAL

File: `longtail-guard-refusal-court-demo.mp4` — 78,6 dtk (ffprobe),
1280×720, 30fps, H.264 + AAC, voiceover Inggris baru + subtitle Inggris
terbakar, atribusi "Data provided by CoinGecko" (footer permanen + beat
penutup "Data by CoinGecko"). Tanpa tanda DRAFT/pending.

Angka satu set dari run live final (`output-live/LIVE-RUN.json`,
2026-12-14 20:02 UTC): 218 token, 105 OUT_OF_SCOPE, 56 REFUSED,
18 WATCH, 39 PAPER; WOO 89 & PORTAL 85 ditolak (ATH -99%/-100%);
door top10 dipimpin FIGHT 86; exhibit FIGHT mint authority hidup,
top5 72,98%, likuiditas 0,166% mcap, INDICATION ONLY.

## Regenerasi
1. `CONFIG` + `SENT` di `render.py` = angka/narasi final; voiceover.mp3
   direkam dari teks `SENT` persis (TTS speed 125, raw 85,68 dtk;
   renderer atempo ke ~78 dtk).
2. Baris terminal + hash akta dibaca otomatis dari `output-live/`.
3. `python3 render.py` (±90 dtk render), lalu ffprobe + cek qa-*.png.

## Blocker
- Belum publish/posting/upload/submit — menunggu persetujuan Shina.
- Key tidak disentuh/di-rotate.
