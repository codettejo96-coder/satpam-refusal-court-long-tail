#!/usr/bin/env python3
"""LongTail Guard — Refusal Court demo video renderer (1280x720, 30fps).
Numbers live in CONFIG: swap after live rerun, re-run this script.
Data source: output-live/report.json (CoinGecko Demo live run 2026-12-14).
"""
import json, math, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "longtail-guard-refusal-court-demo.mp4")
VO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voiceover.mp3")

# ---- CONFIG: swap these after rerun -------------------------------------
CONFIG = dict(
    fetched_at="2026-12-14 20:02 UTC", total=218,
    allow=39, watch=18, block=56, oos=105, mints_resolved=142,
    woo=dict(score=89, ath=-99, turnover="61.08%", change7d="+47.8%"),
    portal=dict(score=85, ath=-100, turnover="99.48%", change7d="+33.4%"),
    pending_rerun=False,
)
report = json.load(open(os.path.join(ROOT, "output-live/report.json")))
ledger = json.load(open(os.path.join(ROOT, "output-live/paper-ledger.json")))
term_lines = []
for sym in ["PREOPAI", "FIGHT", "PUMPCADE", "WOO", "PORTAL", "APE", "SI"]:
    v = next(x for x in report if x["symbol"] == sym)
    term_lines.append(f"{v['symbol']:6} score={v['score']:3} grade={v['grade']} "
                      f"{v['decision']:11} {v['reasons'][0][:40]}")
import hashlib
deed_hash = hashlib.sha256(json.dumps(next(x for x in report if x["symbol"]=="WOO"), sort_keys=True).encode()).hexdigest()[:16]

W, H, FPS = 1280, 720, 30
BG, INK, MUT = (13, 17, 23), (230, 237, 243), (139, 148, 158)
RED, AMBER, GREEN, GOLD = (207, 34, 46), (210, 153, 34), (46, 160, 67), (240, 198, 116)
PAPER, PANEL, LINE = (245, 240, 225), (22, 27, 34), (48, 54, 61)
F = "/usr/share/fonts/truetype/dejavu/"
def font(name, size): return ImageFont.truetype(F + name, size)
FB, FR, FM, FMB = "DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf"

# VO sentences (must match voiceover.mp3 text) -> beat index
SENT = [
 ("Of a thousand long-tail tokens, only a handful have a reason to live.", 0),
 ("So we built a court. Every token stands trial.", 0),
 ("Most get stamped: refused, in writing.", 0),
 ("This is LongTail Guard, an autonomous agent.", 1),
 ("It pulls the Solana ecosystem from the CoinGecko API, then tries 218 tokens, one by one.", 1),
 ("First, 105 are out of scope: stablecoins, tokenized equities, wrapped and staking receipts.", 1),
 ("Not long-tail risk at all.", 1),
 ("Here is the twist. WOO scored 89 out of 100. PORTAL scored 85.", 2),
 ("Refused anyway — both collapsed 99% or more from their all-time highs.", 2),
 ("The score measures temptation. The gate makes the decision.", 2),
 ("Every refusal comes with a written deed: the score, the hard rule that fired, the source, and the timestamp.", 3),
 ("56 tokens were refused in this run. 18 were put on watch.", 3),
 ("Only 39 passed the door — and even they enter a paper ledger only: capped, hash-chained, auditable.", 4),
 ("FIGHT leads the door list at 86. Nothing is signed. No real funds ever move.", 4),
 ("One exhibit, on-chain. FIGHT passed the door — but its mint authority is still live.", 5),
 ("Its top five token accounts hold 72.98 percent, and visible liquidity is just 0.166 percent of market cap.", 5),
 ("Indication only, not an accusation: structure, not a verdict.", 5),
 ("Data by CoinGecko.", 6),
 ("LongTail Guard — the Refusal Court of the long tail.", 6),
 ("Don't chase the long tail blind.", 6),
]
_raw = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
     "-of", "csv=p=0", VO]))
SPEED = max(0.95, min(1.18, _raw / 78.0))  # target ~78s, inside 60-90s
vo_dur = _raw / SPEED
words = [len(s.split()) for s, _ in SENT]
total_w = sum(words)
spans, t = [], 0.0
for (s, b), w in zip(SENT, words):
    d = vo_dur * w / total_w
    spans.append((t, t + d, s, b)); t += d
beats = {}
for a, b_, s, bt in spans:
    lo, hi = beats.get(bt, (a, b_)); beats[bt] = (min(lo, a), max(hi, b_))
DUR = vo_dur + 0.6
print(f"VO {vo_dur:.1f}s video {DUR:.1f}s beats:",
      {k: (round(v[0],1), round(v[1],1)) for k, v in beats.items()})

def ease(p): return 1 - (1 - max(0, min(1, p))) ** 3
def center(d, y, text, f, fill=INK, x=W // 2):
    d.text((x, y), text, font=f, fill=fill, anchor="ma")
def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w_ in text.split():
        if d.textlength(cur + " " + w_, font=f) > maxw and cur:
            lines.append(cur); cur = w_
        else: cur = (cur + " " + w_).strip()
    if cur: lines.append(cur)
    return lines

def stamp(img, cx, cy, text, scale=1.0, color=RED, angle=-8):
    f = font(FB, int(64 * scale))
    tw = int(ImageDraw.Draw(img).textlength(text, font=f)) + 48
    th = int(96 * scale)
    s = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.rounded_rectangle([4, 4, tw - 5, th - 5], 12, outline=color + (255,), width=6)
    d.text((tw // 2, th // 2), text, font=f, fill=color + (255,), anchor="mm")
    s = s.rotate(angle, expand=True, resample=Image.BICUBIC)
    img.paste(s, (cx - s.width // 2, cy - s.height // 2), s)

def chrome(d, img):
    d.text((36, 26), "⚖  LONGTAIL GUARD — REFUSAL COURT", font=font(FB, 22), fill=GOLD)
    if CONFIG["pending_rerun"]:
        d.text((W - 36, 26), "LIVE RUN", font=font(FR, 18),
               fill=AMBER, anchor="ra")
    d.text((36, H - 34),
           f"Data provided by CoinGecko · live run {CONFIG['fetched_at']} · paper only, not financial advice",
           font=font(FR, 16), fill=MUT)

def subtitle(d, text):
    f = font(FB, 30)
    lines = wrap(d, text, f, 1080)
    bh = len(lines) * 40 + 22
    d.rounded_rectangle([70, H - 64 - bh, W - 70, H - 64], 14, fill=(0, 0, 0))
    for i, ln in enumerate(lines):
        center(d, H - 64 - bh + 12 + i * 40, ln, f, (255, 255, 255))

def beat0(img, d, p):
    a = ease(p / 0.25)
    center(d, 130, "THE REFUSAL COURT", font(FB, 76), INK)
    center(d, 222, "of the Long Tail", font(FR, 40), GOLD)
    center(d, 300, "Every token stands trial. Most don't leave.", font(FR, 30), MUT)
    if p > 0.55:
        q = ease((p - 0.55) / 0.18)
        stamp(img, W // 2, 470, "REFUSED", scale=0.6 + 0.7 * q)

def beat1(img, d, p):
    d.rounded_rectangle([90, 90, W - 90, 560], 16, fill=(5, 8, 12), outline=LINE, width=2)
    for i, c in enumerate([RED, AMBER, GREEN]):
        d.ellipse([120 + i * 34, 112, 140 + i * 34, 132], fill=c)
    fm = font(FM, 24)
    cmd = "$ python3 -m longtail_guard.app --live"
    n = int(len(cmd) * min(1, p / 0.18))
    d.text((120, 152), cmd[:n] + ("▌" if p < 0.2 else ""), font=fm, fill=GREEN)
    if p > 0.2:
        d.text((120, 192), f"CoinGecko Demo API · solana-ecosystem · {CONFIG['fetched_at']}",
               font=font(FM, 21), fill=MUT)
    shown = int(len(term_lines) * ease(max(0, (p - 0.28) / 0.5)))
    for i, ln in enumerate(term_lines[:shown]):
        col = RED if "BLOCK" in ln else GREEN if "ALLOW" in ln else AMBER
        d.text((120, 238 + i * 40), ln, font=font(FM, 20), fill=col)
    cnt = int(CONFIG["total"] * ease(max(0, (p - 0.28) / 0.62)))
    fr = cnt / CONFIG["total"]
    d.text((120, 238 + len(term_lines) * 40 + 6),
           f"tried {cnt}/{CONFIG['total']}  OUT {int(CONFIG['oos']*fr)} · REFUSED {int(CONFIG['block']*fr)} · WATCH {int(CONFIG['watch']*fr)} · DOOR {int(CONFIG['allow']*fr)}",
           font=font(FMB, 24), fill=GOLD)

def card(img, d, x, sym, cfg, p, stamp_at):
    d.rounded_rectangle([x, 120, x + 470, 540], 18, fill=PANEL, outline=LINE, width=2)
    center(d, 150, sym, font(FB, 58), INK, x + 235)
    sc = int(cfg["score"] * ease(p / 0.35))
    center(d, 228, f"{sc}", font(FB, 110), GOLD, x + 235)
    center(d, 352, "score / 100 — temptation", font(FR, 22), MUT, x + 235)
    center(d, 392, f"turnover {cfg['turnover']} of mcap · 7d {cfg['change7d']}",
           font(FM, 21), INK, x + 235)
    center(d, 428, f"ATH {cfg['ath']}% — dead-chart risk", font(FMB, 24), RED, x + 235)
    if p > stamp_at:
        q = ease((p - stamp_at) / 0.15)
        stamp(img, x + 235, 490, "REFUSED", scale=0.45 + 0.35 * q)

def beat2(img, d, p):
    center(d, 76, "SCORE 89 AND 85. STILL REFUSED.", font(FB, 40), INK)
    card(img, d, 110, "WOO", CONFIG["woo"], p, 0.55)
    card(img, d, 700, "PORTAL", CONFIG["portal"], p, 0.68)

def beat3(img, d, p):
    slide = int(560 * (1 - ease(p / 0.3)))
    x0, y0 = 340, 70 + slide
    d.rounded_rectangle([x0, y0, x0 + 600, y0 + 452], 8, fill=PAPER)
    ink = (30, 30, 30)
    center(d, y0 + 26, "DEED OF REFUSAL", font(FB, 36), ink, x0 + 300)
    center(d, y0 + 76, "akta penolakan · LongTail Guard", font(FR, 20), (90, 90, 90), x0 + 300)
    rows = [("Token", "WOO (woo-network)"), ("Score", "89 / 100 · grade A"),
            ("Verdict", "BLOCK — refused at the gate"),
            ("Hard rule", "dead-chart risk: -99% from ATH"),
            ("Evidence", "turnover 61.08% · 7d +47.8%"),
            ("Source", "CoinGecko Demo API (live)"),
            ("Fetched", CONFIG["fetched_at"]),
            ("Receipt hash", deed_hash + "… (recomputable)")]
    shown = int(len(rows) * ease(max(0, (p - 0.25) / 0.55)))
    for i, (k, v) in enumerate(rows[:shown]):
        y = y0 + 126 + i * 40
        d.text((x0 + 44, y), k, font=font(FB, 21), fill=(90, 90, 90))
        d.text((x0 + 196, y), v, font=font(FM, 20), fill=ink)
    if p > 0.82:
        stamp(img, x0 + 430, y0 + 398, "REFUSED", scale=0.5)

def beat4(img, d, p):
    center(d, 80, "THE DOOR LIST", font(FB, 44), INK)
    doors = [("OUT OF SCOPE", CONFIG["oos"], MUT, "never long-tail risk"),
             ("REFUSED", CONFIG["block"], RED, "stamped, in writing"),
             ("WATCH", CONFIG["watch"], AMBER, "not through the door"),
             ("PAPER DOOR", CONFIG["allow"], GREEN, "paper only · capped 5%")]
    for i, (name, num, col, note) in enumerate(doors):
        x = 52 + i * 302
        q = ease(max(0, (p - i * 0.06) / 0.25))
        d.rounded_rectangle([x, 160, x + 282, 520], 18, fill=PANEL, outline=col, width=3)
        center(d, 196, name, font(FB, 27), col, x + 141)
        center(d, 262, str(int(num * q)), font(FB, 104), INK, x + 141)
        center(d, 420, note, font(FR, 18), MUT, x + 141)
        bw = int(222 * q * num / CONFIG["total"])
        d.rounded_rectangle([x + 30, 462, x + 252, 486], 6, fill=LINE)
        if bw > 4: d.rounded_rectangle([x + 30, 462, x + 30 + bw, 486], 6, fill=col)
    center(d, 532, "Nothing signed · no real funds · auditable", font(FR, 20), GOLD)

def beat5(img, d, p):
    center(d, 86, "EXHIBIT: FIGHT, ON-CHAIN", font(FB, 42), INK)
    d.rounded_rectangle([240, 160, W - 240, 500], 18, fill=PANEL, outline=AMBER, width=3)
    rows = [("Gate", "ALLOW_PAPER · score 86 · door list #1"),
            ("Mint authority", "STILL LIVE - can mint more (freeze: none)"),
            ("Top-5 token accounts", "72.98% of supply (top-10 83.23%)"),
            ("Exit door", "liquidity ~$134k = 0.166% of market cap")]
    shown = int(len(rows) * ease(p / 0.6)) + (1 if p > 0.05 else 0)
    for i, (k, v) in enumerate(rows[:min(shown, len(rows))]):
        y = 206 + i * 68
        d.text((300, y), k, font=font(FB, 25), fill=GOLD)
        d.text((300, y + 32), v, font=font(FM, 23), fill=INK)
    if p > 0.7:
        stamp(img, W - 360, 452, "INDICATION ONLY", scale=0.42, color=AMBER)

def beat6(img, d, p):
    center(d, 150, "⚖  LONGTAIL GUARD", font(FB, 68), INK)
    center(d, 240, "The Refusal Court of the Long Tail", font(FR, 36), GOLD)
    center(d, 330, "Data by CoinGecko", font(FB, 40), GREEN)
    center(d, 392, "CoinGecko Demo API · Solana ecosystem · autonomous agent run",
           font(FR, 24), MUT)
    if p > 0.55:
        center(d, 470, "Don't chase the long tail blind.", font(FB, 38), RED)

BEATS = [beat0, beat1, beat2, beat3, beat4, beat5, beat6]

def frame(t):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    bt = max(b for b, (a, z) in beats.items() if t >= a - 0.001)
    a, z = beats[bt]
    p = min(1.0, (t - a) / max(0.01, z - a))
    BEATS[bt](img, d, p)
    chrome(d, img)
    sub = next((s for x, y, s, _ in spans if x <= t < y), None)
    if sub: subtitle(d, sub)
    return img

proc = subprocess.Popen(
    ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
     "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
     "-i", VO, "-filter:a", f"atempo={SPEED},loudnorm=I=-16:TP=-1.5",
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
     "-c:a", "aac", "-b:a", "160k", "-t", f"{DUR:.2f}", OUT],
    stdin=subprocess.PIPE)
n = int(DUR * FPS)
for i in range(n):
    proc.stdin.write(frame(i / FPS).tobytes())
    if i % 300 == 0: print(f"frame {i}/{n}", flush=True)
proc.stdin.close(); proc.wait()
print("done", OUT, proc.returncode)
# contact sheet for visual QA
for tt in [3, beats[1][0] + 6, beats[2][0] + 7, beats[3][0] + 6,
           beats[4][0] + 5, beats[5][0] + 4, DUR - 2]:
    frame(min(tt, DUR - 0.1)).save(
        os.path.join(os.path.dirname(OUT), f"qa-{tt:05.1f}s.png"))
