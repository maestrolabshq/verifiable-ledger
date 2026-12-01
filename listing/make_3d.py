#!/usr/bin/env python3
"""Compose 3D-style marketing images from the preview PNGs (Chromium + CSS 3D)."""
import base64, pathlib, subprocess, tempfile

HERE = pathlib.Path(__file__).parent


def uri(name):
    return "data:image/png;base64," + base64.b64encode((HERE / name).read_bytes()).decode()


CSS = """
*{box-sizing:border-box;margin:0}
html,body{width:1280px;height:720px;overflow:hidden;background:#060b16}
body{background:
 radial-gradient(700px 420px at 15% 10%,rgba(61,224,255,.28),transparent 70%),
 radial-gradient(700px 460px at 90% 95%,rgba(255,79,216,.26),transparent 70%),#060b16;
 font-family:'Noto Sans',system-ui,sans-serif;color:#eaf6ff;position:relative}
.grid{position:absolute;left:-200px;right:-200px;bottom:-40px;height:380px;
 background:linear-gradient(rgba(61,224,255,.18) 1px,transparent 1px) 0 0/60px 60px,
 linear-gradient(90deg,rgba(61,224,255,.18) 1px,transparent 1px) 0 0/60px 60px;
 transform:perspective(500px) rotateX(62deg);transform-origin:bottom;
 -webkit-mask-image:linear-gradient(transparent,#000 70%);mask-image:linear-gradient(transparent,#000 70%)}
.stage{position:absolute;inset:0;perspective:1600px;transform-style:preserve-3d}
.s{position:absolute;border-radius:18px;border:1px solid rgba(127,208,255,.45);
 box-shadow:0 40px 70px rgba(0,0,0,.65),0 0 40px rgba(61,224,255,.28)}
.s img{display:block;width:100%;border-radius:17px}
.a{width:280px;left:700px;top:90px;transform:rotateY(-24deg) rotateX(6deg) rotateZ(2deg) translateZ(-120px)}
.b{width:270px;left:960px;top:150px;transform:rotateY(-30deg) rotateX(6deg) rotateZ(3deg) translateZ(-260px);opacity:.92}
.c{width:310px;left:430px;top:110px;transform:rotateY(-18deg) rotateX(4deg) rotateZ(1deg) translateZ(60px);
 box-shadow:0 50px 80px rgba(0,0,0,.7),0 0 50px rgba(255,79,216,.35);border-color:rgba(255,140,230,.55)}
.copy{position:absolute;left:64px;top:170px;width:340px;z-index:5}
.k{font-size:13px;letter-spacing:.2em;text-transform:uppercase;color:#3de0ff;font-weight:700}
h1{font:700 48px/1.05 'Noto Serif',Georgia,serif;margin:14px 0;
 text-shadow:0 0 30px rgba(61,224,255,.45)}
p{color:#b9cde3;font-size:18px;line-height:1.5}
.tag{display:inline-block;margin-top:22px;padding:9px 16px;border-radius:99px;
 border:1px solid #ffc857;color:#ffc857;font-weight:700;font-size:14px;
 box-shadow:0 0 22px rgba(255,200,87,.3)}
"""


def hero():
    return f"""<style>{CSS}</style><div class=grid></div>
<div class=copy><div class=k>Verifiable pick ledger</div>
<h1>Proof, not promises.</h1>
<p>Every tip locked before kickoff. Anyone can check it.</p>
<span class=tag>Sample data shown</span></div>
<div class=stage>
<div class="s b"><img src="{uri('5-one-command.png')}"></div>
<div class="s a"><img src="{uri('3-reveal.png')}"></div>
<div class="s c"><img src="{uri('1-share-card.png')}"></div>
</div>"""


def shot(html, out):
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(html)
    base = ["chromium", "--headless=new", "--hide-scrollbars", "--window-size=1280,720",
            "--virtual-time-budget=2000", f"--screenshot={out}", "file://" + f.name]
    if subprocess.run(base, capture_output=True).returncode:
        subprocess.run(base[:2] + ["--no-sandbox"] + base[2:], capture_output=True, check=True)


if __name__ == "__main__":
    shot(hero(), str(HERE / "6-hero-3d.png"))
    print("ok 6-hero-3d.png")
