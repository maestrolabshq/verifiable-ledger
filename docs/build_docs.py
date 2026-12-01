#!/usr/bin/env python3
"""Builds colour, print-ready HTML and PDF copies of the Markdown docs.

  python3 docs/build_docs.py

Needs the 'markdown' package (pip install markdown). Chromium is optional (PDF only).
Outputs docs/Start-Here-Guide.{html,pdf} (from START-HERE.md), docs/Product-Guide.{html,pdf} (from README.md) and docs/Gumroad-Listing.{html,pdf}.
"""
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
DOCS = [
    ("START-HERE.md", "Start-Here-Guide", "Start Here", "Set up your ledger from zero, step by step"),
    ("README.md", "Product-Guide", "Product Guide", "Setup, commands and how the proof works"),
    ("LISTING.md", "Gumroad-Listing", "Gumroad Listing", "Copy, price and preview images, ready to paste"),
]

CSS = """
@page{size:A4;margin:0}
:root{--bg:#060b16;--surface:#0b1426;--raise:#11203a;--line:#245283;--ink:#eaf6ff;--body:#b9cde3;--muted:#7f9bbb;
--sage:#3df2b5;--gold:#ffc857;--coral:#ff5c8a;--sky:#6aa8ff;
--serif:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,"DejaVu Serif",serif;
--sans:system-ui,-apple-system,"Segoe UI",Roboto,Arial,"DejaVu Sans",sans-serif;
--mono:ui-monospace,"SF Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace}
*{box-sizing:border-box}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact;background:var(--bg)}
body{margin:0 auto;max-width:860px;padding:36px 28px 60px;background:var(--bg);color:var(--body);font:15px/1.7 var(--sans)}
.cover{padding:34px 34px 30px;border:1px solid #2a5a8a;border-radius:18px;margin-bottom:34px;box-shadow:0 0 40px rgba(0,200,255,.15);
background:radial-gradient(520px 240px at 100% 0,rgba(0,200,255,.45),transparent 70%),radial-gradient(420px 220px at 0 100%,rgba(255,60,200,.32),transparent 70%),var(--surface)}
.kicker{font:600 12px var(--sans);letter-spacing:.2em;text-transform:uppercase;color:#3de0ff}
.cover h1{font:600 42px/1.12 var(--serif);color:#9defff;margin:12px 0 8px;letter-spacing:-.01em}
.cover p{margin:0;color:var(--muted);font-size:16px}
.chips{margin-top:18px;display:flex;gap:8px;flex-wrap:wrap}
.chips span{font:600 12px var(--sans);padding:3px 12px;border-radius:99px;border:1px solid var(--line);color:var(--sage);background:rgba(61,242,181,.08)}
h1,h2,h3{font-family:var(--serif);color:var(--ink);line-height:1.25;break-after:avoid}
h1.top{display:none}
h2{font-size:26px;margin:42px 0 14px;padding:0 0 10px 16px;border-bottom:1px solid var(--line);border-left:5px solid #3de0ff}
h2:nth-of-type(4n+2){border-left-color:#ff4fd8} h2:nth-of-type(4n+3){border-left-color:var(--sage)} h2:nth-of-type(4n+4){border-left-color:var(--gold)}
h3{font-size:19px;margin:26px 0 8px;color:#3de0ff}
p{margin:0 0 14px} a{color:#3de0ff} strong{color:var(--ink)} em{color:var(--ink)}
ul,ol{padding-left:24px;margin:0 0 16px} li{margin:5px 0} li::marker{color:#ff4fd8}
code{font:13px var(--mono);background:var(--raise);color:#3de0ff;padding:1px 6px;border-radius:5px;border:1px solid var(--line)}
pre{background:#050913;border:1px solid #4a3d1a;border-left:4px solid #ffc857;box-shadow:0 0 18px rgba(255,200,87,.12);border-radius:10px;padding:14px 18px;overflow-x:auto;margin:0 0 18px;break-inside:avoid}
pre code{background:none;border:0;padding:0;color:#ffd166;font-size:12.5px;line-height:1.65;white-space:pre-wrap;word-break:break-word}
table{border-collapse:separate;border-spacing:0;width:100%;margin:0 0 20px;border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:14px;break-inside:avoid}
th{background:var(--raise);color:#ff6fe0;text-align:left;font:600 12px var(--sans);letter-spacing:.1em;text-transform:uppercase;padding:10px 14px}
td{padding:9px 14px;border-top:1px solid var(--line);vertical-align:top}
.callout{border:1px solid var(--line);border-left:5px solid var(--gold);background:rgba(255,200,87,.07);border-radius:10px;padding:14px 18px;margin:0 0 18px;break-inside:avoid}
.callout.warn{border-left-color:var(--coral);background:rgba(255,92,138,.07)}
.callout.good{border-left-color:var(--sage);background:rgba(61,242,181,.07)}
.callout p:last-child{margin:0}
footer{margin-top:44px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:12.5px}
table.sheet{width:100%;border:0;border-radius:0;margin:0;font-size:inherit;overflow:visible;break-inside:auto}table.sheet td{border:0;padding:0}
.sp{height:15mm}
@media print{body{max-width:none;padding:0 14mm}}
"""


def callouts(body):
    """Style notable paragraphs and the disclaimer as coloured boxes."""
    def box(m, cls):
        return f'<div class="callout {cls}">{m.group(0)}</div>'
    body = re.sub(r"<p><strong>(Honest limits|Before publishing)[^<]*</strong>.*?</p>", lambda m: box(m, "warn"), body, flags=re.S)
    body = re.sub(r"<p><strong>(Why \$|Suggested price|Price)[^<]*</strong>.*?</p>", lambda m: box(m, "good"), body, flags=re.S)
    body = re.sub(r"(<h2[^>]*>DISCLAIMER</h2>)\s*(<p>.*?</p>)", r'\1<div class="callout warn">\2</div>', body, flags=re.S)
    body = re.sub(r"<p>(The scripts never print your bot token\..*?)</p>", r'<div class="callout good"><p>\1</p></div>', body, flags=re.S)
    return body


def build(src, slug, title, tagline):
    text = (ROOT / src).read_text(encoding="utf-8")
    text = re.sub(r"^# .*\n", "", text, count=1)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    body = callouts(body)
    page = (f'<!DOCTYPE html><html lang="en-AU"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Verifiable Pick Ledger · {title}</title><style>{CSS}</style></head><body>"
            f'<div class="cover"><div class="kicker">Verifiable Pick Ledger</div><h1>{html.escape(title)}</h1>'
            f'<p>{html.escape(tagline)}</p><div class="chips"><span>Self-hosted</span><span>Telegram</span><span>SHA-256 hash chain</span><span>Read-only visuals</span></div></div>'
            f"{body}<footer>Verifiable Pick Ledger · record-keeping tool, not betting advice.</footer></body></html>")
    page = page.replace("<body>", '<body><table class="sheet"><thead><tr><td><div class="sp"></div></td></tr></thead><tfoot><tr><td><div class="sp"></div></td></tr></tfoot><tbody><tr><td>', 1)
    page = page.replace("</body>", "</td></tr></tbody></table></body>")
    out = ROOT / "docs" / f"{slug}.html"
    out.write_text(page, encoding="utf-8")
    browser = next((shutil.which(n) for n in ("chromium", "chromium-browser", "google-chrome") if shutil.which(n)), None)
    if not browser:
        print(f"{slug}.html ok (no Chromium, PDF skipped)")
        return
    with tempfile.TemporaryDirectory() as prof:
        for sandbox in ([], ["--no-sandbox"]):
            r = subprocess.run([browser, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", *sandbox,
                                "--no-pdf-header-footer", f"--print-to-pdf={out.with_suffix('.pdf')}", out.as_uri()],
                               capture_output=True, timeout=120)
            if r.returncode == 0:
                print(f"{slug}.html + .pdf ok")
                return
    print(f"{slug}.pdf FAILED")
    sys.exit(1)


if __name__ == "__main__":
    for d in DOCS:
        build(*d)
