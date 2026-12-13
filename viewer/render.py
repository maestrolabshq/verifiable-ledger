#!/usr/bin/env python3
"""Turns the ledger into read-only, shareable visuals. Standard library only (Chromium is
used, if installed, for PNG/PDF).

  python3 viewer/render.py --input ledger.json --out ledger-out --title "Name"
  python3 viewer/render.py --demo --out ledger-demo

Outputs: ledger.html (self-verifying page), ledger.json (for verify.py --chain),
ledger.pdf, card.png (share card) and guide-1..5.png (Telegram how-to slides).
"""
import argparse
import html
import json
import math
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from canonical import GENESIS_HASH, commitment_hash, pick_payload  # noqa: E402
from stats import compute_stats  # noqa: E402

SUBTITLE = "Every pick is locked with a fingerprint before kickoff, then revealed so anyone can check it."


def check(entries):
    """Per-entry status using the same hash rules as the bot. Returns (statuses, problems)."""
    expect, out, problems = GENESIS_HASH, [], 0
    for e in entries:
        link = e["prev_hash"] == expect
        ok = None
        if e.get("payload") is not None and e.get("salt"):
            ok = commitment_hash(e["payload"], bytes.fromhex(e["salt"]), e["prev_hash"]) == e["hash"]
        elif e.get("status") == "revealed":
            # A revealed pick must publish its payload and salt; hiding them
            # makes it unverifiable, so it counts as a problem.
            ok = False
        problems += (not link) + (ok is False)
        out.append({"link": link, "hash": ok})
        expect = e["hash"]
    return out, problems


def summarize(entries):
    rows = [(e["result"], e["payload"]["odds"], e["payload"]["stake_units"])
            for e in entries if e.get("result") and e.get("payload")]
    s = compute_stats(rows)
    curve, c = [], Decimal(0)
    for e in entries:
        if e.get("result") and e.get("payload"):
            o, st = Decimal(e["payload"]["odds"]), Decimal(e["payload"]["stake_units"])
            c += st * (o - 1) if e["result"] == "win" else -st if e["result"] == "loss" else 0
            curve.append(float(c))
    s["curve"] = curve
    return s


def demo_entries():
    """A valid, clearly-labelled sample chain (fixed salts so output is reproducible)."""
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    picks = [
        ("Arsenal v Chelsea", "Match Odds", "Arsenal", "2.10", "2.00", "win"),
        ("Real Madrid v Getafe", "Asian Handicap -1.5", "Real Madrid", "1.95", "1.00", "loss"),
        ("Bayern v Dortmund", "Over/Under 2.5", "Over 2.5", "1.80", "2.00", "win"),
        ("Inter v Napoli", "Both Teams To Score", "Yes", "1.72", "1.50", "win"),
        ("PSG v Lyon", "Match Odds", "PSG", "1.55", "3.00", "win"),
        ("Man City v Spurs", "Over/Under 3.5", "Under 3.5", "2.40", "1.00", "loss"),
        ("Liverpool v Everton", "Match Odds", "Liverpool", "1.65", "2.00", "win"),
        ("Roma v Lazio", "Draw No Bet", "Roma", "1.90", "1.50", "push"),
        ("Ajax v PSV", "Both Teams To Score", "Yes", "1.66", "2.00", "loss"),
        ("Benfica v Porto", "Match Odds", "Benfica", "2.30", "1.00", "win"),
        ("Barcelona v Sevilla", "Asian Handicap -1", "Barcelona", "2.05", "2.00", "win"),
        ("Juventus v Milan", "Over/Under 2.5", "Under 2.5", "1.88", "1.50", "loss"),
        ("Atletico v Valencia", "Match Odds", "Atletico", "1.78", "2.00", None),
        ("Napoli v Atalanta", "Both Teams To Score", "Yes", "1.70", "1.00", None),
    ]
    out, prev, n = [], GENESIS_HASH, len(picks)
    for i, (fx, mk, sel, odds, stake, res) in enumerate(picks, 1):
        kick = now - timedelta(days=(n - i) * 2 + (0 if res else -1), hours=1)
        if i == n:
            kick = now + timedelta(hours=26)
        salt = bytes([i]) * 16
        payload = pick_payload(tipster="@demo_tipster", fixture=fx, market=mk, selection=sel, odds=odds,
                               stake_units=stake, kickoff_utc=kick.strftime("%Y-%m-%dT%H:%M:%SZ"))
        h = commitment_hash(payload, salt, prev)
        revealed = kick <= now
        committed = kick - timedelta(hours=20)
        out.append({
            "id": i, "prev_hash": prev, "hash": h, "status": "revealed" if revealed else "committed",
            "committed_at": committed.isoformat(), "kickoff_at": kick.isoformat(),
            "revealed_at": kick.isoformat() if revealed else None, "channel_message_id": 100 + i,
            "result": res if revealed else None, "settled_at": (kick + timedelta(hours=3)).isoformat() if res and revealed else None,
            "payload": payload if revealed else None, "salt": salt.hex() if revealed else None,
        })
        prev = h
    return out


def build_html(entries, meta):
    tpl = (HERE / "ledger.html.tpl").read_text(encoding="utf-8")
    data = json.dumps({"entries": entries, "meta": meta}, ensure_ascii=True).replace("</", "<\\/")
    return tpl.replace("__TITLE__", html.escape(meta["title"])).replace("__DATA__", data)


# ---------- shared look for the PNG visuals ----------
CSS = """
:root{--bg:#060b16;--surface:#0b1426;--raise:#11203a;--line:#245283;--ink:#eaf6ff;--body:#b9cde3;--muted:#7f9bbb;
--sage:#3df2b5;--gold:#ffc857;--coral:#ff5c8a;
--serif:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua",Georgia,"DejaVu Serif",serif;
--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,"DejaVu Sans",sans-serif;
--mono:ui-monospace,"SF Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace}
*{box-sizing:border-box;margin:0}
body{width:1080px;height:1350px;background:radial-gradient(800px 460px at 95% -60px,rgba(0,200,255,.42),transparent 70%),radial-gradient(700px 420px at -10% 85%,rgba(255,60,200,.28),transparent 70%),var(--bg);
color:var(--body);font:28px/1.5 var(--sans);padding:70px 72px 56px;display:flex;flex-direction:column;overflow:hidden}
.brand{font:600 22px var(--sans);letter-spacing:.2em;text-transform:uppercase;color:#3de0ff}
h1{font:600 64px/1.1 var(--serif);color:var(--ink);background:linear-gradient(90deg,#eaf6ff,#7fe9ff 55%,#ff8ae6);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;letter-spacing:-.015em;margin:20px 0 16px}
.lead{font-size:31px;color:var(--muted);max-width:880px}
.foot{margin-top:auto;flex:none;display:flex;justify-content:space-between;align-items:center;color:var(--muted);font-size:22px;letter-spacing:.04em;
border-top:1px solid var(--line);padding-top:26px}
.step{display:inline-flex;align-items:center;gap:14px;font:600 24px var(--sans);letter-spacing:.16em;color:#ff6fe0}
.step b{width:46px;height:46px;border-radius:50%;border:2px solid #ff6fe0;box-shadow:0 0 16px rgba(255,111,224,.5);display:grid;place-items:center;font-size:24px;letter-spacing:0}
.chat{margin:36px 0 0;background:#081224;border:1px solid var(--line);border-radius:32px;padding:36px 32px;display:flex;flex-direction:column;gap:20px}
.chan{display:flex;align-items:center;gap:16px;padding-bottom:20px;border-bottom:1px solid #17314f;color:#e8edf2;font:600 27px var(--sans)}
.chan i{width:52px;height:52px;border-radius:50%;background:linear-gradient(135deg,#3df2b5,#1aa5d6);display:block}
.chan small{display:block;font:400 20px var(--sans);color:#6f8fb3}
.bub{background:#10233f;border-radius:8px 26px 26px 26px;padding:24px 28px;color:#e8edf2;font-size:27px;line-height:1.5;max-width:900px;position:relative}
.bub .t{position:absolute;right:20px;bottom:10px;font-size:18px;color:#6f8fb3}
.bub .h{font-weight:600}
.m{font-family:var(--mono);font-size:23px;word-break:break-all;color:#d4e6f8;line-height:1.45}
.hl{outline:3px solid var(--gold);outline-offset:6px;border-radius:10px;background:rgba(255,200,87,.10)}
.hl.g{outline-color:var(--sage);background:rgba(61,242,181,.10)}
.hl.r{outline-color:var(--coral);background:rgba(255,92,138,.10)}
.tag{display:inline-block;margin:12px 0 0;font:600 20px var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--gold)}
.tag.g{color:var(--sage)} .tag.r{color:var(--coral)}
.note{margin:26px 0 22px;display:grid;gap:16px}
.note p{font-size:28px;color:var(--body);padding-left:26px;border-left:3px solid var(--gold)}
.note p b{color:var(--ink);font-weight:600}
.term{margin-top:46px;background:#050913;border:1px solid var(--line);border-radius:24px;overflow:hidden}
.term .bar{display:flex;gap:10px;padding:18px 24px;background:#0a1428;border-bottom:1px solid var(--line)}
.term .bar i{width:16px;height:16px;border-radius:50%;background:#24406a;display:block}
.term pre{padding:30px 32px;font:25px/1.7 var(--mono);color:#d4e6f8;white-space:pre-wrap}
.term .p{color:var(--gold)} .term .ok{color:var(--sage)} .term .d{color:#6f8fb3}
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:44px}
.k{background:linear-gradient(160deg,#0e1b34,var(--surface));box-shadow:0 0 30px rgba(0,170,255,.14);border:1px solid var(--line);border-radius:24px;padding:26px 28px}
.k label{display:block;font:600 20px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.k span{display:block;font:600 64px/1.15 var(--serif);color:#7fe9ff;margin-top:8px}
.k .pos{color:var(--sage)} .k .neg{color:var(--coral)}
.seal{box-shadow:0 0 36px rgba(61,242,181,.2);margin-top:26px;display:flex;gap:22px;align-items:center;padding:26px 30px;border-radius:24px;border:1px solid rgba(61,242,181,.3);background:rgba(61,242,181,.08)}
.seal.bad{border-color:rgba(255,92,138,.3);background:rgba(255,92,138,.08)}
.seal svg{width:54px;height:54px;flex:none}
.seal b{display:block;color:var(--ink);font:600 31px var(--serif)} .seal small{font-size:22px;color:var(--muted);display:block;line-height:1.4}
.chart{margin-top:26px;box-shadow:0 0 40px rgba(0,170,255,.14);background:var(--surface);border:1px solid var(--line);border-radius:24px;padding:26px 26px 12px}
.chart label{font:600 20px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.chips{display:grid;gap:28px;margin-top:52px}
.chip{display:flex;gap:26px;align-items:flex-start;background:var(--surface);border:1px solid var(--line);border-radius:26px;padding:36px 36px}
.chip i{flex:none;width:64px;height:64px;border-radius:50%;display:grid;place-items:center;font:600 34px var(--sans);font-style:normal;border:2px solid}
.chip.r i{color:var(--coral);border-color:var(--coral)} .chip.g i{color:var(--sage);border-color:var(--sage)}
.chip b{display:block;color:var(--ink);font:600 33px/1.3 var(--serif)} .chip span{font-size:26px;color:var(--muted)}
.mini{margin-top:34px;background:var(--surface);border:1px solid var(--line);border-radius:26px;padding:30px 34px}
.mini .id{font:600 20px var(--mono);color:var(--muted)} .mini .f{font:600 40px/1.25 var(--serif);color:var(--ink);margin:6px 0}
.mini .v{margin-top:18px;color:var(--sage);font-size:25px}
"""

SHIELD = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
          'stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/></svg>')


def page(body):
    return f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{body}</body></html>'


def foot(tag):
    return f'<div class="foot"><span>{html.escape(tag)}</span><span>Verify, don\'t trust.</span></div>'


def curve_svg(curve, w=930, h=380):
    if len(curve) < 2:
        return '<div style="padding:60px 0;text-align:center;color:#7f9bbb;font-size:24px">Curve appears after two settled picks</div>'
    L, R, T, B = 64, 14, 16, 30
    ys = [0.0] + curve
    lo, hi = min(ys), max(ys)
    pad = (hi - lo or 1) * 0.14
    y0, y1 = lo - pad, hi + pad
    X = lambda i: L + i * (w - L - R) / (len(curve) - 1)
    Y = lambda v: T + (1 - (v - y0) / (y1 - y0)) * (h - T - B)
    line = "".join(f'{"L" if i else "M"}{X(i):.1f} {Y(v):.1f}' for i, v in enumerate(curve))
    area = f"{line}L{X(len(curve) - 1):.1f} {Y(0):.1f}L{X(0):.1f} {Y(0):.1f}Z"
    col = "#3df2b5" if curve[-1] >= 0 else "#ff5c8a"
    raw = (y1 - y0) / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    ticks = [round(k * step, 10) for k in range(math.ceil(y0 / step), math.floor(y1 / step) + 1)]
    grid = "".join(
        f'<line x1="{L}" x2="{w - R}" y1="{Y(g):.1f}" y2="{Y(g):.1f}" stroke="#1b3556"/>'
        f'<text x="{L - 10}" y="{Y(g) + 6:.1f}" text-anchor="end" fill="#7f9bbb" font-size="18" font-family="monospace">{g:g}</text>'
        for g in ticks)
    return (f'<svg viewBox="0 0 {w} {h}" width="100%"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{col}" stop-opacity=".3"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></linearGradient></defs>'
            f'{grid}<line x1="{L}" x2="{w - R}" y1="{Y(0):.1f}" y2="{Y(0):.1f}" stroke="#ffc857" stroke-opacity=".6" stroke-dasharray="6 6"/>'
            f'<path d="{area}" fill="url(#g)"/><path d="{line}" fill="none" stroke="{col}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{X(len(curve) - 1):.1f}" cy="{Y(curve[-1]):.1f}" r="8" fill="#060b16" stroke="{col}" stroke-width="4"/></svg>')


def signed(d, suffix=""):
    d = Decimal(d)
    return f'{"+" if d > 0 else "−" if d < 0 else ""}{abs(d)}{suffix}'


def card_html(entries, meta, s, problems):
    cls = "pos" if s["units"] > 0 else "neg" if s["units"] < 0 else ""
    rec = f'{s["wins"]}–{s["losses"]}' + (f'–{s["voids"]}' if s["voids"] else "")
    verified = sum(1 for e in entries if e.get("payload"))
    tip = entries[-1]["hash"] if entries else GENESIS_HASH
    demo = '<span style="-webkit-text-fill-color:#ffc857;margin-left:18px;color:#ffc857;border:1px solid rgba(255,200,87,.4);border-radius:99px;padding:2px 18px;font-size:20px;letter-spacing:.12em;vertical-align:middle">SAMPLE DATA</span>' if meta["demo"] else ""
    seal = (f'<div class="seal bad">{SHIELD}<div><b>{problems} problem(s) found</b><small>Open ledger.html to see which pick.</small></div></div>'
            if problems else
            f'<div class="seal">{SHIELD.replace("<svg", "<svg style=color:#3df2b5")}<div><b>Chain intact</b>'
            f'<small>{len(entries)} picks linked · {verified} revealed and re-checked</small></div></div>')
    body = f"""<div class="brand">Verified Pick Ledger</div>
<h1>{html.escape(meta["title"])}{demo}</h1>
<p class="lead">Locked before kickoff. Revealed after. Checkable by anyone.</p>
<div class="kpis"><div class="k"><label>Record</label><span>{rec}</span></div>
<div class="k"><label>Units</label><span class="{cls}">{signed(s["units"])}</span></div>
<div class="k"><label>ROI</label><span class="{cls}">{signed(s["roi"], "%")}</span></div></div>
<div class="chart"><label>Profit curve · units</label>{curve_svg(s["curve"])}</div>
{seal}
<div class="foot" style="margin-top:auto;align-items:flex-start;flex-direction:column;gap:6px"><span>CHAIN TIP · compare with the channel</span>
<span class="m" style="font-size:20px;color:#b9cde3">{tip}</span></div>"""
    return page(body)


def bubble_lock(e, hl=True):
    p = e["prev_hash"]
    return (f'<div class="bub"><div class="h">🔒 Pick #{e["id"]} committed</div>'
            f'<div class="{"hl" if hl else ""}" style="margin:12px 0"><div>Hash:</div><div class="m">{e["hash"]}</div></div>'
            f'<div>Prev:</div><div class="m" style="color:#6f8fb3">{p}</div>'
            f'<div style="margin-top:10px">Kickoff: {e["kickoff_at"][:16].replace("T", " ")} UTC<br>Details are sealed until kickoff.</div></div>')


def bubble_reveal(e):
    pl = json.dumps(e["payload"], sort_keys=True, separators=(",", ":"))
    return (f'<div class="bub"><div class="h">🔓 Pick #{e["id"]} revealed</div>'
            f'<div class="hl g" style="margin:12px 0"><div>Payload:</div><div class="m">{html.escape(pl).replace(",", ",<wbr>")}</div>'
            f'<div style="margin-top:8px">Salt:</div><div class="m">{e["salt"]}</div></div>'
            f'<div>Hash:</div><div class="m">{e["hash"]}</div></div>')


def chat(inner, name="Your Channel"):
    return f'<div class="chat"><div class="chan"><i></i><div>{html.escape(name)}<small>public channel</small></div></div>{inner}</div>'


def guide_slides(entries, meta):
    ex = next((e for e in entries if e.get("payload") and e.get("salt")), None)
    if ex is None:
        return []
    chan = meta.get("channel") or "Your Channel"
    sealed = {**ex, "payload": None}
    f = foot(f"Guide · {chan}")
    s1 = page(f'<div class="step"><b>1</b>SPOT THE LOCK</div><h1>The fingerprint comes first.</h1>'
              f'<p class="lead">Before kickoff, the channel shows only a long code. Telegram stamps the time, so nobody can back-date it.</p>'
              f'{chat(bubble_lock(sealed), chan)}'
              f'<div class="note"><p><b>Hash</b> = a one-way fingerprint of the pick. Change one letter and it changes completely.</p></div>{f}')
    s2 = page(f'<div class="step"><b>2</b>WATCH THE REVEAL</div><h1>At kickoff, the pick is shown.</h1>'
              f'<p class="lead">The tipster must post the exact pick and a secret salt. The Hash underneath is the same one from step 1.</p>'
              f'{chat(bubble_reveal(ex), chan)}'
              f'<div class="note"><p><b>Same Hash as the 🔒 post?</b> Then the pick was set in stone before the match.</p></div>{f}')
    s3 = page(f'<div class="step"><b>3</b>CHECK IT YOURSELF</div><h1>Let your browser do the maths.</h1>'
              f'<p class="lead">Open <b style="color:#eaf6ff">ledger.html</b> on any phone or laptop. It recomputes every fingerprint on your device. No account, no install.</p>'
              f'<div class="mini"><div class="id">#{ex["id"]}</div><div class="f">{html.escape(ex["payload"]["fixture"])}</div>'
              f'<div>{html.escape(ex["payload"]["market"])} · {html.escape(ex["payload"]["selection"])}</div>'
              f'<div class="v">✓ Matches the fingerprint locked before kickoff</div></div>'
              f'<div class="seal" style="margin-top:34px">{SHIELD.replace("<svg", "<svg style=color:#3df2b5")}<div><b>Chain intact</b>'
              f'<small>every link connects · every reveal matches</small></div></div>'
              f'<div class="note"><p>Prefer to see the maths? <b>verify.py</b> does the same check offline in one line.</p></div>{f}')
    s4 = page(f'<div class="step"><b>4</b>KNOW THE RED FLAGS</div><h1>What a cheat looks like.</h1>'
              f'<div class="chips">'
              f'<div class="chip r"><i>✕</i><div><b>🔒 post, but no 🔓 reveal</b><span>A pick that is never revealed may have been hidden because it lost. Ask why.</span></div></div>'
              f'<div class="chip r"><i>✕</i><div><b>Hash does not match</b><span>The revealed pick was changed after the fact. The ledger turns red.</span></div></div>'
              f'<div class="chip r"><i>✕</i><div><b>Broken “Prev” link</b><span>A pick was deleted or reordered. Every later link fails to connect.</span></div></div>'
              f'<div class="chip g"><i>✓</i><div><b>Green seal on the ledger</b><span>Every link connects and every reveal matches its fingerprint.</span></div></div>'
              f'</div>{f}')
    s5 = page(f'<div class="step"><b>★</b>FOR THE TIPSTER</div><h1>Publish in 60 seconds.</h1>'
              f'<p class="lead">One command builds the ledger, the share card and these guides from your live database.</p>'
              f'<div class="term"><div class="bar"><i></i><i></i><i></i></div><pre><span class="d"># from the verifiable-ledger folder</span>\n'
              f'<span class="p">$</span> bash scripts/05-publish.sh\n\n'
              f'<span class="ok">✔</span> Read 14 picks from the database\n<span class="ok">✔</span> Chain intact\n'
              f'<span class="ok">✔</span> ledger-out/ledger.html\n<span class="ok">✔</span> ledger-out/card.png</pre></div>'
              f'<div class="note"><p><b>Post card.png</b> to your channel and pin it.</p><p><b>Share ledger.html or ledger.pdf</b> as a file.</p>'
              f'<p><b>Never delete channel posts.</b> The channel is the proof.</p></div>{f}')
    return [s1, s2, s3, s4, s5]


def find_chromium():
    for n in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        p = shutil.which(n)
        if p:
            return p
    return None


def chromium(browser, args, url):
    base = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            "--disable-extensions", "--allow-file-access-from-files"]
    with tempfile.TemporaryDirectory() as prof:
        for sandbox in ([], ["--no-sandbox"]):
            r = subprocess.run(base + sandbox + [f"--user-data-dir={prof}"] + args + [url],
                               capture_output=True, timeout=120)
            if r.returncode == 0:
                return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="ledger.json exported from the database")
    ap.add_argument("--demo", action="store_true", help="use a valid sample chain, clearly labelled")
    ap.add_argument("--out", default="ledger-out")
    ap.add_argument("--title", default="Tipster Track Record")
    ap.add_argument("--channel", default="", help="@channel or channel id, used for links")
    ap.add_argument("--no-images", action="store_true", help="skip PNG/PDF even if Chromium exists")
    a = ap.parse_args(argv)
    if not (a.input or a.demo):
        ap.error("give --input FILE or --demo")

    entries = demo_entries() if a.demo else json.load(open(a.input, encoding="utf-8"))
    entries.sort(key=lambda e: e["id"])
    statuses, problems = check(entries)
    url = f"https://t.me/{a.channel.lstrip('@')}" if a.channel.startswith("@") else ""
    meta = {"title": "Sample Tipster" if a.demo and a.title == "Tipster Track Record" else a.title,
            "subtitle": SUBTITLE, "channel": a.channel, "channel_url": url, "demo": a.demo,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "ledger.json").write_text(json.dumps(entries, indent=1), encoding="utf-8")
    (out / "ledger.html").write_text(build_html(entries, meta), encoding="utf-8")
    s = summarize(entries)
    print(f"picks={len(entries)} revealed={sum(1 for e in entries if e.get('payload'))} problems={problems}")
    print(f"record={s['wins']}-{s['losses']}-{s['voids']} units={s['units']} roi={s['roi']}%")

    browser = None if a.no_images else find_chromium()
    if not browser:
        print("note: Chromium not found, skipped PNG/PDF (ledger.html is complete)")
        return 1 if problems else 0
    with tempfile.TemporaryDirectory() as tmp:
        pages = [("card", card_html(entries, meta, s, problems))] + \
                [(f"guide-{i}", h) for i, h in enumerate(guide_slides(entries, meta), 1)]
        for name, h in pages:
            src = Path(tmp) / f"{name}.html"
            src.write_text(h, encoding="utf-8")
            ok = chromium(browser, [f"--screenshot={out / (name + '.png')}", "--window-size=1080,1350"], src.as_uri())
            print(("ok  " if ok else "FAIL"), f"{name}.png")
    ok = chromium(browser, [f"--print-to-pdf={out / 'ledger.pdf'}", "--no-pdf-header-footer",
                            "--virtual-time-budget=3000"], (out / "ledger.html").resolve().as_uri())
    print(("ok  " if ok else "FAIL"), "ledger.pdf")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
