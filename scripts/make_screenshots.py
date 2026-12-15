"""Render Refusal Court submission screenshots from a report.json.

  python3 scripts/make_screenshots.py output-live   # live evidence set
  python3 scripts/make_screenshots.py output        # fixture (labelled)

Every number is read from that one report.json, so a live re-run only
needs this script re-run to keep README/screenshots/demo consistent.
Fixture data is stamped as such; never dressed up as live.

Outputs (1280x720 PNG + stamp GIF):
  01-score-89-turned-away.png  hero: WOO 89 / PORTAL 85 refused, stamped
  02-door-list.png             door list: refused first, not scores
  03-refusal-receipt.png       akta/struk penolakan, top refusal
  04-why-most-get-refused.png  refusal reasons counted from the run
  05-stamp.gif                 animated REFUSED stamp (optional extra)
  06-exhibit-fight.png         one-mint on-chain exhibit (indication only)
"""
import collections
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 720
PAPER, INK, MUTED = (244, 236, 216), (26, 26, 24), (96, 90, 76)
RED, AMBER, GREEN = (178, 24, 24), (166, 106, 0), (28, 107, 58)
NAVY, VEST, CARD, LINE = (18, 32, 54), (245, 197, 24), (252, 248, 236), (201, 190, 160)
VERDICT_ID = {"BLOCK": "DITOLAK DI PINTU", "WATCH": "TUNGGU DI LUAR",
              "ALLOW_PAPER": "MASUK (PAPER SAJA)",
              "OUT_OF_SCOPE": "DI LUAR YURISDIKSI"}
VERDICT_EN = {"BLOCK": "TURNED AWAY", "WATCH": "WAIT OUTSIDE",
              "ALLOW_PAPER": "LET IN - PAPER ONLY",
              "OUT_OF_SCOPE": "OUT OF SCOPE"}
COLOR = {"BLOCK": RED, "WATCH": AMBER, "ALLOW_PAPER": GREEN,
         "OUT_OF_SCOPE": MUTED}


def font(size, bold=False, mono=False):
    name = ("DejaVuSansMono-Bold.ttf" if mono and bold else
            "DejaVuSansMono.ttf" if mono else
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    for base in ("/usr/share/fonts/truetype/dejavu/", ""):
        try:
            return ImageFont.truetype(base + name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def receipt_hash(verdict):
    """SHA-256 over the canonical refusal record in report.json.

    A receipt self-hash anyone can recompute; NOT a claim that refusals
    sit in the paper-trade ledger.
    """
    return hashlib.sha256(
        json.dumps(verdict, sort_keys=True).encode()).hexdigest()


def wrap(draw, text, fnt, max_w):
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def stamp(img, center, text, angle=-11, size=54, color=RED):
    layer = Image.new("RGBA", (820, 240), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fnt = font(size, True)
    tw = d.textlength(text, font=fnt)
    x, y = (820 - tw) / 2, (240 - size) / 2 - 6
    d.rounded_rectangle([x - 26, y - 14, x + tw + 26, y + size + 22],
                        radius=12, outline=color + (235,), width=7)
    d.text((x, y), text, font=fnt, fill=color + (235,))
    layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
    img.paste(layer, (center[0] - layer.width // 2,
                      center[1] - layer.height // 2), layer)
    return img


def header(draw, kicker, title, banner):
    draw.rectangle([0, 0, W, 118], fill=NAVY)
    draw.rectangle([0, 118, W, 130], fill=VEST)
    draw.text((48, 22), kicker, font=font(19, True), fill=VEST)
    draw.text((48, 50), title, font=font(38, True), fill=(255, 255, 255))
    draw.text((48, 146), banner, font=font(18, mono=True), fill=MUTED)


def footer(draw, note):
    draw.line([48, H - 52, W - 48, H - 52], fill=LINE, width=2)
    draw.text((48, H - 40), note, font=font(16), fill=MUTED)
    right = "Data provided by CoinGecko"
    draw.text((W - 48 - draw.textlength(right, font=font(16, True)), H - 40),
              right, font=font(16, True), fill=INK)


def card(draw, box, verdict):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(box, radius=14, fill=CARD, outline=LINE, width=2)
    draw.text((x0 + 28, y0 + 22), verdict["symbol"], font=font(44, True), fill=INK)
    draw.text((x0 + 28, y0 + 78), verdict["coin_id"], font=font(17, mono=True), fill=MUTED)
    score, fnt = str(verdict["score"]), font(84, True)
    draw.text((x1 - 28 - draw.textlength(score, font=fnt), y0 + 14), score, font=fnt, fill=INK)
    label = "/ 100 temptation score"
    draw.text((x1 - 28 - draw.textlength(label, font=font(15)), y0 + 108),
              label, font=font(15), fill=MUTED)
    y = y0 + 150
    for reason in verdict["reasons"]:
        for line in wrap(draw, reason, font(19), x1 - x0 - 56):
            draw.text((x0 + 28, y), line, font=font(19), fill=INK); y += 26
        y += 4


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "output-live"
    with open(os.path.join(ROOT, src, "report.json")) as f:
        verdicts = json.load(f)
    fixture = any(v["provenance"]["source"] == "FIXTURE-SYNTHETIC" for v in verdicts)
    ts = verdicts[0]["provenance"].get("fetched_at", "")[:16].replace("T", " ")
    counts = collections.Counter(v["decision"] for v in verdicts)
    n, refused = len(verdicts), counts.get("BLOCK", 0)
    banner = ("FIXTURE-SYNTHETIC DATA - demo only, not live prices" if fixture else
              f"LIVE CoinGecko run - {ts} UTC - {n} checked - "
              f"{counts.get('OUT_OF_SCOPE',0)} out of scope - {refused} refused - "
              f"{counts.get('WATCH',0)} watch - {counts.get('ALLOW_PAPER',0)} paper")
    out = os.path.join(ROOT, "screenshots-live" if src == "output-live" else "screenshots")
    os.makedirs(out, exist_ok=True)
    blocked = sorted((v for v in verdicts if v["decision"] == "BLOCK"),
                     key=lambda v: -v["score"])
    heroes, top = blocked[:2], (blocked[0]["score"] if blocked else 0)

    # 01 hero
    img = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(img)
    header(d, "SATPAM - REFUSAL COURT OF THE LONG TAIL",
           f"Score {top}. Still not getting in.", banner)
    d.text((48, 182), "The score measures temptation. The gate makes the decision.",
           font=font(22, True), fill=INK)
    card(d, (48, 232, 620, 560), heroes[0])
    if len(heroes) > 1:
        card(d, (660, 232, 1232, 560), heroes[1])
    stamp(img, (W // 2, 508), "DITOLAK DI PINTU", size=46)
    d = ImageDraw.Draw(img)
    d.text((48, 586), "Turned away under a written rule at a stated timestamp - "
                      "not a scam verdict, not financial advice.",
           font=font(18), fill=MUTED)
    footer(d, "satpam = Indonesian for the guard at the gate")
    img.save(os.path.join(out, f"01-score-{top}-turned-away.png"))

    # 02 door list: four decisions, door top-10, top refusals
    img = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(img)
    header(d, "SATPAM - THE DOOR LIST", "Refused first. Scores second.", banner)
    x = 48
    for decision in ("OUT_OF_SCOPE", "BLOCK", "WATCH", "ALLOW_PAPER"):
        d.rounded_rectangle([x, 190, x + 276, 308], radius=14, fill=CARD,
                            outline=COLOR[decision], width=4)
        d.text((x + 22, 202), str(counts.get(decision, 0)),
               font=font(60, True), fill=COLOR[decision])
        d.text((x + 22, 272), VERDICT_ID[decision], font=font(16, True), fill=INK)
        x += 300
    door = sorted((v for v in verdicts if v["decision"] == "ALLOW_PAPER"),
                  key=lambda v: -v["score"])[:10]
    d.text((48, 332), "Door list - top 10 let in (paper only, capped 5%):",
           font=font(21, True), fill=GREEN)
    y = 370
    for i, v in enumerate(door):
        cx = 48 if i < 5 else 660
        if i == 5: y = 370
        d.text((cx, y), f"{v['symbol']:11}", font=font(21, True, mono=True), fill=INK)
        d.text((cx + 190, y), f"score {v['score']}", font=font(19), fill=MUTED)
        d.text((cx + 300, y), "MASUK (PAPER)", font=font(17, True), fill=GREEN)
        y += 40
    d.text((48, 586), "Highest refusals: " + " - ".join(
        f"{v['symbol']} {v['score']}" for v in blocked[:3]) +
        "  (dead-chart risk, ATH collapse)", font=font(19, True), fill=RED)
    footer(d, "Every token stands trial. Most do not get in.")
    img.save(os.path.join(out, "02-door-list.png"))

    # 03 akta / struk penolakan
    v = heroes[0]
    img = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(img)
    header(d, "AKTA PENOLAKAN - REFUSAL RECEIPT",
           "Don't trust the bouncer. Check his list.", banner)
    d.rounded_rectangle([300, 186, 980, 640], radius=6, fill=CARD, outline=LINE, width=2)
    mint = v["provenance"].get("mint") or "not resolved in this run"
    rows = [("TOKEN", f"{v['symbol']}  ({v['coin_id']})"),
            ("TEMPTATION SCORE", f"{v['score']} / 100  (grade {v['grade']})"),
            ("DECISION", f"{VERDICT_ID[v['decision']]}  [{v['decision']}]"),
            ("RULE THAT FIRED", v["reasons"][0]),
            ("EVIDENCE", v["reasons"][-1]),
            ("SOURCE FIELDS", "CoinGecko ath_change_percentage, turnover, FDV/mcap"),
            ("FETCHED AT", v["provenance"].get("fetched_at", "")),
            ("SOLANA MINT", mint),
            ("RECEIPT SHA-256", receipt_hash(v)[:40] + "...")]
    y = 202
    for label, value in rows:
        d.text((340, y), label, font=font(15, True, mono=True), fill=MUTED)
        for line in wrap(d, value, font(19), 600):
            d.text((340, y + 20), line, font=font(18), fill=INK); y += 23
        y += 22
    stamp(img, (880, 296), "REFUSED", angle=-14, size=40)
    footer(d, "Recompute the hash from report.json - same record, same hash")
    img.save(os.path.join(out, "03-refusal-receipt.png"))

    # 04 why most get refused
    reasons = collections.Counter(v["reasons"][0].split(":")[0] for v in blocked)
    labels = {"illiquid": "Too illiquid to exit (turnover < 0.5% of mcap)",
              "dead-chart risk": "Collapsed from ATH (< -97%)",
              "dilution overhang": "Dilution overhang (FDV/mcap > 8x)",
              "pump-chasing": "Pumping too hard to chase (+60% / 24h)"}
    img = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(img)
    header(d, "SATPAM - THE COURT RECORD",
           f"Why {refused} of {n} were turned away", banner)
    y = 230
    for key, count in reasons.most_common():
        d.text((48, y), labels.get(key, key), font=font(22, True), fill=INK)
        d.text((1050, y), str(count), font=font(34, True), fill=RED)
        bar_w = int(880 * count / max(reasons.values()))
        d.rounded_rectangle([48, y + 42, 48 + bar_w, y + 66], radius=6, fill=RED)
        y += 104
    d.text((48, y + 6), "First hard rule that fired, per refused token. "
                        "One token, one count.", font=font(18), fill=MUTED)
    d.text((48, y + 44), f"Plus {counts.get('OUT_OF_SCOPE',0)} out of scope before trial: "
           "stablecoin / tokenized equity / RWA / wrapped / liquid staking.",
           font=font(18), fill=MUTED)
    footer(d, "Of 1,000 tokens, only 50-100 have a reason to live - "
              "the rest get stamped, in writing")
    img.save(os.path.join(out, "04-why-most-get-refused.png"))

    # 06 one-mint on-chain exhibit (indication only)
    ex_path = os.path.join(ROOT, src, "exhibit-onchain.json")
    if os.path.exists(ex_path):
        ex = json.load(open(ex_path))
        img = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(img)
        header(d, "EXHIBIT - ONE MINT, ON-CHAIN",
               f"{ex['symbol']} passed the door. Then we looked closer.", banner)
        auth = ex["authority"]; conc = ex["holder_concentration"]
        rows = [
            ("GATE", f"{ex['gate_decision']} - temptation score {ex['temptation_score']} / 100"),
            ("MINT", ex["mint"]),
            ("MINT AUTHORITY", f"STILL LIVE - {auth['mint_authority'][:18]}... (can mint more)"),
            ("FREEZE AUTHORITY", "none" if not auth.get("freeze_authority") else auth["freeze_authority"]),
            ("TOP-5 TOKEN ACCOUNTS", f"{conc['top5_pct']:.2f}% of supply (top-10 {conc['top10_pct']:.2f}%)"),
            ("EXIT DOOR", f"visible liquidity ${ex['liquidity']['total_market_liquidity_usd']:,.0f} "
                          f"= {ex['exit']['liquidity_to_mcap_pct']:.3f}% of market cap"),
            ("SOURCES", "Solana RPC getAccountInfo/getTokenSupply - RugCheck - CoinGecko"),
        ]
        y = 196
        for label, value in rows:
            d.text((48, y), label, font=font(16, True, mono=True), fill=MUTED)
            d.text((48, y + 24), value, font=font(21, True), fill=INK)
            y += 57
        stamp(img, (980, 545), "INDICATION ONLY", angle=-9, size=34, color=AMBER)
        d = ImageDraw.Draw(img)
        d.text((48, 612), "Structure, not accusation: token accounts are not proven owners; "
                          "pools/vaults may sit at the top.", font=font(17), fill=MUTED)
        footer(d, "Not a scam/rug verdict - not financial advice - paper only")
        img.save(os.path.join(out, "06-exhibit-fight.png"))

    # 05 animated stamp GIF
    frames = []
    for scale in (1.7, 1.45, 1.22, 1.05, 1.0, 1.0):
        frame = Image.new("RGB", (W, H), PAPER); fd = ImageDraw.Draw(frame)
        header(fd, "SATPAM - REFUSAL COURT OF THE LONG TAIL",
               f"Score {top}. Still not getting in.", banner)
        card(fd, (330, 232, 950, 560), heroes[0])
        stamp(frame, (W // 2, 400), "DITOLAK DI PINTU", size=int(54 * scale))
        footer(fd, "satpam = Indonesian for the guard at the gate")
        frames.append(frame)
    frames[0].save(os.path.join(out, "05-stamp.gif"), save_all=True,
                   append_images=frames[1:],
                   duration=[140, 140, 140, 160, 900, 900], loop=0)
    print(f"Wrote 5 PNG + 1 GIF to {out} ({n} checked, {refused} refused, "
          f"hero score {top})")


if __name__ == "__main__":
    main()
