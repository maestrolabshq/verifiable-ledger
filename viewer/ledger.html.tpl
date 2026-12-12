<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>__TITLE__ · Verified Pick Ledger</title>
<style>
:root{
  --bg:#060b16; --surface:#0b1426; --raise:#11203a; --line:#245283; --line-soft:#1b3d68;
  --ink:#eaf6ff; --body:#b9cde3; --muted:#7f9bbb;
  --sage:#3df2b5; --sage-bg:rgba(61,242,181,.10); --sage-line:rgba(61,242,181,.28);
  --gold:#ffc857; --gold-bg:rgba(255,200,87,.10); --gold-line:rgba(255,200,87,.30);
  --coral:#ff5c8a; --coral-bg:rgba(255,92,138,.10); --coral-line:rgba(255,92,138,.30);
  --slate:#7fd0ff; --slate-bg:rgba(127,208,255,.09); --slate-line:rgba(127,208,255,.24);
  --serif:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua",Georgia,serif;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --mono:ui-monospace,"SF Mono",SFMono-Regular,Menlo,Consolas,monospace;
}
*{box-sizing:border-box}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact;-webkit-text-size-adjust:100%}
body{margin:0;background:radial-gradient(800px 420px at 90% -80px,rgba(0,200,255,.34),transparent 70%),radial-gradient(700px 400px at -5% 30%,rgba(255,60,200,.22),transparent 70%),var(--bg);
  color:var(--body);font:15px/1.6 var(--sans);-webkit-font-smoothing:antialiased;
  -webkit-user-select:none;user-select:none}
.wrap{max-width:980px;margin:0 auto;padding:40px 24px 64px}
.mono{font-family:var(--mono)}

header{display:flex;gap:24px;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;margin-bottom:32px}
.brand{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:12px;letter-spacing:.16em;text-transform:uppercase;font-weight:600}
.brand svg{width:22px;height:22px;stroke:#3de0ff}
h1{font:600 clamp(30px,5vw,44px)/1.1 var(--serif);color:var(--ink);background:linear-gradient(90deg,#eaf6ff,#7fe9ff 55%,#ff8ae6);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;margin:14px 0 6px;letter-spacing:-.01em}
.sub{color:var(--muted);margin:0;max-width:46ch}
.demo{-webkit-text-fill-color:var(--gold);display:inline-block;margin-left:12px;padding:2px 10px;border:1px solid var(--gold-line);background:var(--gold-bg);color:var(--gold);
  border-radius:99px;font:600 11px/1.6 var(--sans);letter-spacing:.12em;vertical-align:middle}

.seal{min-width:270px;max-width:360px;padding:16px 18px;border-radius:14px;border:1px solid var(--line);background:var(--surface);display:flex;gap:14px;align-items:center}
.seal .dot{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;flex:none;border:1px solid var(--line);color:var(--muted)}
.seal .dot svg{width:20px;height:20px}
.seal b{display:block;color:var(--ink);font-weight:600}
.seal small{color:var(--muted);font-size:12.5px;line-height:1.4;display:block}
.seal.ok{box-shadow:0 0 34px rgba(61,242,181,.22);border-color:var(--sage-line);background:linear-gradient(var(--sage-bg),var(--sage-bg)),var(--surface)}
.seal.ok .dot{border-color:var(--sage-line);color:var(--sage)}
.seal.bad{border-color:var(--coral-line);background:linear-gradient(var(--coral-bg),var(--coral-bg)),var(--surface)}
.seal.bad .dot{border-color:var(--coral-line);color:var(--coral)}

.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:12px}
.kpi{background:linear-gradient(160deg,#0f1d38,var(--surface));border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.kpi label{display:block;font-size:11.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:600}
.kpi .v{font:600 30px/1.2 var(--serif);color:#7fe9ff;margin-top:6px;font-variant-numeric:tabular-nums}
.kpi .v.pos{color:var(--sage);text-shadow:0 0 18px rgba(61,242,181,.45)} .kpi .v.neg{color:var(--coral)}
.kpi .v small{font:500 18px var(--serif);color:var(--muted)}
.kpi>small{color:var(--muted);font-size:12.5px}

.panel{background:linear-gradient(160deg,#0e1b34,var(--surface));box-shadow:0 0 34px rgba(0,170,255,.12);border:1px solid var(--line);border-radius:14px;padding:18px 18px 10px;margin-bottom:36px}
.panel h2{font:600 12px/1 var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0 0 8px}
.panel svg{width:100%;height:auto;display:block}
.empty{color:var(--muted);padding:26px 0;text-align:center}

.bar{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin-bottom:18px}
h2.sec{font:600 24px/1.2 var(--serif);color:var(--ink);margin:0}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:99px;padding:3px;background:var(--surface)}
.seg button{all:unset;cursor:pointer;padding:5px 14px;border-radius:99px;font-size:13px;color:var(--muted)}
.seg button:hover{color:var(--ink)}
.seg button[aria-pressed=true]{background:var(--raise);color:var(--ink)}
.seg button:focus-visible,summary:focus-visible,.copy:focus-visible{outline:2px solid var(--gold);outline-offset:2px}

.chain{position:relative;margin:0;padding:0;list-style:none}
.chain::before{content:"";position:absolute;left:19px;top:20px;bottom:20px;width:2px;background:linear-gradient(var(--line),var(--line-soft))}
.pick{position:relative;padding-left:54px;margin-bottom:14px}
.pick[hidden]{display:none}
.node{position:absolute;left:8px;top:22px;width:24px;height:24px;border-radius:50%;background:var(--bg);border:2px solid var(--line);display:grid;place-items:center;color:var(--muted)}
.node svg{width:12px;height:12px}
.pick.won .node{border-color:var(--sage);color:var(--sage);box-shadow:0 0 12px rgba(61,242,181,.6)} .pick.lost .node{border-color:var(--coral);color:var(--coral)}
.pick.sealed .node{border-color:var(--gold);color:var(--gold)} .pick.bad .node{border-color:var(--coral);background:var(--coral-bg);color:var(--coral)}
.card{background:linear-gradient(160deg,#0e1b34,var(--surface));box-shadow:0 0 26px rgba(0,170,255,.08);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.top{display:flex;gap:12px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap}
.id{font:600 12px/1 var(--mono);color:var(--muted);letter-spacing:.04em}
.fix{font:600 19px/1.3 var(--serif);color:var(--ink);margin:4px 0 2px}
.sel{color:var(--body)} .sel span{color:var(--muted)}
.pills{display:flex;gap:6px;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:6px;padding:3px 11px;border-radius:99px;border:1px solid var(--slate-line);background:var(--slate-bg);color:var(--slate);font-size:12.5px;font-weight:600;white-space:nowrap}
.pill.won{border-color:var(--sage-line);background:var(--sage-bg);color:var(--sage)}
.pill.lost{border-color:var(--coral-line);background:var(--coral-bg);color:var(--coral)}
.pill.sealed{border-color:var(--gold-line);background:var(--gold-bg);color:var(--gold)}
.facts{display:flex;gap:26px;flex-wrap:wrap;margin:14px 0 4px}
.facts div{min-width:64px} .facts label{display:block;font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.facts span{font:600 17px/1.5 var(--serif);color:var(--ink);font-variant-numeric:tabular-nums}
.facts .small{font:500 14px/1.9 var(--sans)}
.veil{display:flex;gap:8px;margin:14px 0 4px}
.veil i{height:10px;border-radius:5px;background:var(--raise);display:block}
.vline{margin-top:12px;font-size:13px;display:flex;gap:7px;align-items:center;color:var(--muted)}
.vline svg{width:15px;height:15px;flex:none}
.vline.ok{color:var(--sage)} .vline.bad{color:var(--coral)} .vline.lock{color:var(--gold)}
details{margin-top:10px;border-top:1px solid var(--line-soft);padding-top:8px}
summary{cursor:pointer;color:var(--muted);font-size:13px;list-style:none;display:flex;align-items:center;gap:6px;width:max-content}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸";font-size:11px;transition:transform .15s}
details[open] summary::before{transform:rotate(90deg)}
.proof{display:grid;grid-template-columns:90px 1fr;gap:6px 14px;margin:12px 0 4px;font-size:12.5px;-webkit-user-select:text;user-select:text}
.proof dt{color:var(--muted)} .proof dd{margin:0;font-family:var(--mono);color:var(--body);word-break:break-all;line-height:1.5}
.proof a{color:var(--gold);text-decoration:none;border-bottom:1px solid var(--gold-line)}
.copy{all:unset;cursor:pointer;margin-left:8px;font:600 11px var(--sans);color:var(--muted);border:1px solid var(--line);border-radius:99px;padding:1px 9px}
.copy:hover{color:var(--ink);border-color:var(--muted)}

.how{margin-top:44px;display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.how .step{background:var(--surface);border:1px solid var(--line-soft);border-radius:14px;padding:16px 18px}
.how b{display:block;color:var(--ink);font:600 16px var(--serif);margin:6px 0 4px}
.how .n{font:600 11px var(--sans);letter-spacing:.14em;color:#ff6fe0}
.how p{margin:0;font-size:13.5px;color:var(--muted)}
.limits{margin-top:14px;padding:16px 18px;border:1px solid var(--gold-line);border-radius:14px;background:var(--gold-bg);color:var(--body);font-size:13.5px}
.limits b{color:var(--gold)}
footer{margin-top:28px;color:var(--muted);font-size:12px;line-height:1.7}
footer .mono{color:var(--body);word-break:break-all;-webkit-user-select:text;user-select:text}
footer a{color:var(--gold)}

@media(max-width:760px){.kpis{grid-template-columns:repeat(2,1fr)}.how{grid-template-columns:1fr}.seal{width:100%;max-width:none}}
@media(prefers-reduced-motion:no-preference){.pick{animation:rise .35s ease both}@keyframes rise{from{opacity:0;transform:translateY(4px)}}}
@media print{.seg,.copy{display:none}details>*{display:block}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <div class="brand"><svg viewBox="0 0 24 24" fill="none" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1-1"/></svg>Verified Pick Ledger</div>
    <h1 id="title"></h1>
    <p class="sub" id="sub"></p>
  </div>
  <div class="seal" id="seal" role="status" aria-live="polite">
    <div class="dot"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg></div>
    <div><b>Checking the chain…</b><small>Your browser is recomputing every fingerprint.</small></div>
  </div>
</header>

<section class="kpis" aria-label="Summary" id="kpis"></section>
<section class="panel" aria-label="Units over time"><h2>Profit curve · units</h2><div id="chart"></div></section>

<div class="bar">
  <h2 class="sec">Every pick, in order</h2>
  <div class="seg" role="group" aria-label="Filter picks" id="seg"></div>
</div>
<ol class="chain" id="chain"></ol>

<section class="how" aria-label="How it works">
  <div class="step"><span class="n">1 · LOCKED</span><b>Fingerprint first</b><p>Before kickoff only a hash is posted to the public Telegram channel. Telegram stamps the time.</p></div>
  <div class="step"><span class="n">2 · REVEALED</span><b>Shown at kickoff</b><p>The pick and a secret salt are posted. Anyone can hash them and compare.</p></div>
  <div class="step"><span class="n">3 · CHAINED</span><b>No quiet deletions</b><p>Each fingerprint contains the one before it. Remove or reorder a pick and every later link breaks.</p></div>
</section>
<div class="limits"><b>Honest limits.</b> This proves <em>when</em> a pick was committed and that it was not edited or removed. It does not prove the odds were available at a bookmaker. Results are entered by the tipster, are not covered by the fingerprint, and are labelled “self-reported”. This page is only a view: the proof is the public channel, so compare the chain tip below with it.</div>
<footer>
  <div>Generated <span id="gen"></span> <span id="chlink"></span></div>
  <div>Chain tip <span class="mono" id="tip"></span></div>
  <div style="margin-top:10px">Record-keeping output, not betting advice. Gambling laws vary by jurisdiction.</div>
</footer>
</div>

<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const E = D.entries, M = D.meta, GENESIS = "0".repeat(64);
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ICON = {
  check:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  x:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  lock:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>',
  dash:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M7 12h10"/></svg>',
  shield:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/></svg>',
  warn:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.5v.01"/></svg>'
};

/* SHA-256: WebCrypto when available, otherwise a small pure-JS fallback. */
function sha256Fallback(m){
  const prime=n=>{for(let d=2;d*d<=n;d++)if(n%d===0)return false;return true};
  const K=[],H=[];
  for(let p=2;K.length<64;p++)if(prime(p)){if(H.length<8)H.push(Math.floor((Math.sqrt(p)%1)*4294967296)>>>0);K.push(Math.floor((Math.cbrt(p)%1)*4294967296)>>>0)}
  const l=m.length,t=new Uint8Array(((l+9+63)>>6)<<6);t.set(m);t[l]=128;
  const dv=new DataView(t.buffer);dv.setUint32(t.length-8,Math.floor(l/536870912));dv.setUint32(t.length-4,(l<<3)>>>0);
  const w=new Uint32Array(64),rr=(x,s)=>(x>>>s)|(x<<(32-s));
  for(let o=0;o<t.length;o+=64){
    for(let i=0;i<16;i++)w[i]=dv.getUint32(o+i*4);
    for(let i=16;i<64;i++){const a=rr(w[i-15],7)^rr(w[i-15],18)^(w[i-15]>>>3),b=rr(w[i-2],17)^rr(w[i-2],19)^(w[i-2]>>>10);w[i]=(w[i-16]+a+w[i-7]+b)>>>0}
    let[a,b,c,d,e,f,g,h]=H;
    for(let i=0;i<64;i++){const S1=rr(e,6)^rr(e,11)^rr(e,25),ch=(e&f)^(~e&g),t1=(h+S1+ch+K[i]+w[i])>>>0,
      S0=rr(a,2)^rr(a,13)^rr(a,22),mj=(a&b)^(a&c)^(b&c),t2=(S0+mj)>>>0;
      h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0}
    H[0]=(H[0]+a)>>>0;H[1]=(H[1]+b)>>>0;H[2]=(H[2]+c)>>>0;H[3]=(H[3]+d)>>>0;H[4]=(H[4]+e)>>>0;H[5]=(H[5]+f)>>>0;H[6]=(H[6]+g)>>>0;H[7]=(H[7]+h)>>>0}
  return H.map(x=>x.toString(16).padStart(8,"0")).join("");
}
async function sha256(bytes){
  if(globalThis.crypto&&crypto.subtle){
    try{return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("")}catch(e){}
  }
  return sha256Fallback(bytes);
}
/* Mirrors canonical.py: sorted keys, no spaces, every char outside space..~ escaped. */
function canon(v){
  if(v===null||typeof v!=="object")
    return JSON.stringify(v).replace(/[^ -~]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  if(Array.isArray(v))return"["+v.map(canon).join(",")+"]";
  return"{"+Object.keys(v).sort().map(k=>canon(k)+":"+canon(v[k])).join(",")+"}";
}
const hex2bytes=h=>Uint8Array.from(h.match(/../g)||[],b=>parseInt(b,16));
async function commit(payload,saltHex,prev){
  const a=new TextEncoder().encode(prev+"|"+canon(payload)+"|"),s=hex2bytes(saltHex),u=new Uint8Array(a.length+s.length);
  u.set(a);u.set(s,a.length);return sha256(u);
}
async function verifyAll(){
  let expect=GENESIS;const out=[];
  for(const e of E){
    const r={link:e.prev_hash===expect,hash:null};
    if(e.payload!=null&&e.salt)r.hash=(await commit(e.payload,e.salt,e.prev_hash))===e.hash;
    else if(e.status==="revealed")r.hash=false;
    out.push(r);expect=e.hash;
  }
  return out;
}

const fmt=s=>{const d=new Date(s);return isNaN(d)?"":d.toISOString().slice(0,16).replace("T"," ")+" UTC"};
const units=e=>{if(!e.payload||!e.result)return null;const o=+e.payload.odds,s=+e.payload.stake_units;
  return e.result==="win"?s*(o-1):e.result==="loss"?-s:0};
const sgn=n=>(n>0?"+":n<0?"−":"")+Math.abs(n).toFixed(2);

function summary(){
  let w=0,l=0,v=0,u=0,st=0;
  for(const e of E){const x=units(e);if(x===null)continue;u+=x;
    if(e.result==="win"){w++;st+=+e.payload.stake_units}else if(e.result==="loss"){l++;st+=+e.payload.stake_units}else v++}
  return{w,l,v,u,st,roi:st?u/st*100:0,sealed:E.filter(e=>e.status!=="revealed").length};
}
function renderKpis(S,R){
  const rev=E.filter(e=>e.status==="revealed").length;
  const okRev=R.filter((r,i)=>E[i].status==="revealed"&&r.hash).length;
  const cls=n=>n>0?"pos":n<0?"neg":"";
  $("kpis").innerHTML=
   `<div class="kpi"><label>Record</label><div class="v">${S.w}–${S.l}${S.v?`–${S.v}`:""}</div><small>win–loss${S.v?"–void":""}</small></div>`+
   `<div class="kpi"><label>Units</label><div class="v ${cls(S.u)}">${sgn(S.u)}</div><small>${S.st.toFixed(2)} staked</small></div>`+
   `<div class="kpi"><label>ROI</label><div class="v ${cls(S.roi)}">${S.roi>0?"+":S.roi<0?"−":""}${Math.abs(S.roi).toFixed(1)}%</div><small>on settled picks</small></div>`+
   `<div class="kpi"><label>Verified</label><div class="v">${okRev}<small> / ${rev}</small></div><small>${S.sealed} sealed · ${E.length} total</small></div>`;
}
function renderChart(){
  const pts=[];let c=0;
  for(const e of E){const x=units(e);if(x===null)continue;c+=x;pts.push({id:e.id,y:c})}
  if(pts.length<2){$("chart").innerHTML='<div class="empty">The curve appears after two settled picks.</div>';return}
  const W=900,H=240,L=46,R=18,T=16,B=26;
  const ys=[0,...pts.map(p=>p.y)],lo=Math.min(...ys),hi=Math.max(...ys),pad=(hi-lo||1)*.14;
  const y0=lo-pad,y1=hi+pad,X=i=>L+i*(W-L-R)/(pts.length-1),Y=v=>T+(1-(v-y0)/(y1-y0))*(H-T-B);
  const line=pts.map((p,i)=>`${i?"L":"M"}${X(i).toFixed(1)} ${Y(p.y).toFixed(1)}`).join("");
  const area=`${line}L${X(pts.length-1).toFixed(1)} ${Y(0).toFixed(1)}L${X(0).toFixed(1)} ${Y(0).toFixed(1)}Z`;
  const raw=(y1-y0)/4,mag=Math.pow(10,Math.floor(Math.log10(raw))),step=[1,2,2.5,5,10].map(m=>m*mag).find(x=>x>=raw),grid=[];
  for(let g=Math.ceil(y0/step)*step;g<=y1+1e-9;g+=step)grid.push(Math.round(g/step)*step);
  const last=pts[pts.length-1],col=last.y>=0?"#3df2b5":"#ff5c8a";
  $("chart").innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Cumulative units after each settled pick, ending at ${sgn(last.y)}">
   <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".28"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs>
   ${grid.map(g=>`<line x1="${L}" x2="${W-R}" y1="${Y(g).toFixed(1)}" y2="${Y(g).toFixed(1)}" stroke="#1b3556"/><text x="${L-8}" y="${(Y(g)+4).toFixed(1)}" text-anchor="end" fill="#7f9bbb" font-size="11" font-family="ui-monospace,monospace">${g.toFixed(1)}</text>`).join("")}
   <line x1="${L}" x2="${W-R}" y1="${Y(0).toFixed(1)}" y2="${Y(0).toFixed(1)}" stroke="#ffc857" stroke-opacity=".55" stroke-dasharray="4 4"/>
   <path d="${area}" fill="url(#g)"/><path d="${line}" fill="none" stroke="${col}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round" style="filter:drop-shadow(0 0 6px ${col})"/>
   ${pts.map((p,i)=>`<circle cx="${X(i).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="${i===pts.length-1?5:3}" fill="#060b16" stroke="${col}" stroke-width="2"/>`).join("")}
   <text x="${L}" y="${H-6}" fill="#7f9bbb" font-size="11" font-family="system-ui">Pick #${pts[0].id}</text>
   <text x="${W-R}" y="${H-6}" text-anchor="end" fill="#7f9bbb" font-size="11" font-family="system-ui">Pick #${last.id}</text></svg>`;
}
function state(e,r){
  if(r.link===false||r.hash===false)return"bad";
  if(e.status!=="revealed")return"sealed";
  return e.result==="win"?"won":e.result==="loss"?"lost":"rev";
}
function card(e,r,i){
  const st=state(e,r),p=e.payload,tg=M.channel_url&&e.channel_message_id?`${M.channel_url}/${e.channel_message_id}`:"";
  const label={win:"Won",loss:"Lost",void:"Void",push:"Push"}[e.result];
  const pills=[];
  if(st==="bad")pills.push('<span class="pill lost">Check failed</span>');
  else if(e.status!=="revealed")pills.push('<span class="pill sealed">Sealed</span>');
  else pills.push('<span class="pill">Revealed</span>');
  if(label)pills.push(`<span class="pill ${e.result==="win"?"won":e.result==="loss"?"lost":""}">${label} · ${sgn(units(e))}u</span>`);
  else if(e.status==="revealed")pills.push('<span class="pill">Awaiting result</span>');
  let body,vl;
  if(p){
    body=`<div class="fix">${esc(p.fixture)}</div><div class="sel"><span>${esc(p.market)} ·</span> ${esc(p.selection)}</div>
     <div class="facts"><div><label>Odds</label><span>${(+p.odds).toFixed(2)}</span></div><div><label>Stake</label><span>${(+p.stake_units).toFixed(2)}u</span></div><div><label>Kickoff</label><span class="small">${fmt(e.kickoff_at)}</span></div></div>`;
    vl=r.hash===false?`<div class="vline bad">${ICON.x}Fingerprint check failed or reveal proof is missing.</div>`
      :r.hash===true?`<div class="vline ok">${ICON.check}Matches the fingerprint locked${e.committed_at?" on "+fmt(e.committed_at):""}</div>`
      :`<div class="vline lock">${ICON.lock}Fingerprint not checked: proof is incomplete.</div>`;
  }else{
    body=`<div class="fix">Pick #${e.id} · sealed</div><div class="sel"><span>Details appear at kickoff:</span> ${fmt(e.kickoff_at)}</div><div class="veil"><i style="width:34%"></i><i style="width:22%"></i><i style="width:14%"></i></div>`;
    vl=r.hash===false?`<div class="vline bad">${ICON.x}Reveal proof is missing.</div>`
      :`<div class="vline lock">${ICON.lock}Locked${e.committed_at?" on "+fmt(e.committed_at):""}. Only the fingerprint is public.</div>`;
  }
  if(r.link===false)vl+=`<div class="vline bad">${ICON.x}Chain link broken: a pick before this one was removed or reordered.</div>`;
  const proof=`<dl class="proof"><dt>Fingerprint</dt><dd>${e.hash}</dd><dt>Previous</dt><dd>${e.prev_hash}</dd>`+
    (e.salt?`<dt>Salt</dt><dd>${e.salt}</dd><dt>Payload</dt><dd>${esc(canon(p))}</dd>`:"")+
    (e.result?`<dt>Result</dt><dd>${e.result} (self-reported${e.settled_at?", "+fmt(e.settled_at):""})</dd>`:"")+
    (tg?`<dt>Telegram</dt><dd><a href="${esc(tg)}" target="_blank" rel="noopener">Open the public channel post</a></dd>`:"")+`</dl>`;
  const ic=st==="won"?ICON.check:st==="lost"||st==="bad"?ICON.x:st==="sealed"?ICON.lock:ICON.dash;
  return`<li class="pick ${st}" data-f="${st}" style="animation-delay:${Math.min(i,12)*25}ms"><span class="node">${ic}</span><article class="card">
   <div class="top"><div><span class="id">#${e.id}</span>${body}</div><div class="pills">${pills.join("")}</div></div>${vl}
   <details><summary>Proof &amp; fingerprint <button class="copy" data-c="${e.hash}" type="button">Copy hash</button></summary>${proof}</details></article></li>`;
}
function render(R){
  const rows=E.map((e,i)=>[e,R[i],i]).reverse();
  $("chain").innerHTML=rows.map(([e,r],k)=>card(e,r,k)).join("")||'<li class="empty">No picks committed yet.</li>';
}
function filters(){
  const opts=[["all","All"],["won","Won"],["lost","Lost"],["sealed","Sealed"]];
  $("seg").innerHTML=opts.map(([k,t],i)=>`<button type="button" data-k="${k}" aria-pressed="${i===0}">${t}</button>`).join("");
  $("seg").onclick=ev=>{const b=ev.target.closest("button");if(!b)return;
    for(const x of $("seg").children)x.setAttribute("aria-pressed",x===b);
    for(const li of $("chain").children)li.hidden=b.dataset.k!=="all"&&li.dataset.f!==b.dataset.k};
}
document.addEventListener("click",ev=>{
  const b=ev.target.closest(".copy");if(!b)return;ev.preventDefault();
  (navigator.clipboard?navigator.clipboard.writeText(b.dataset.c):Promise.reject()).then(()=>{b.textContent="Copied"},()=>{b.textContent="Copy failed"});
  setTimeout(()=>b.textContent="Copy hash",1600);
});

(async function(){
  $("title").innerHTML=esc(M.title)+(M.demo?'<span class="demo">SAMPLE DATA</span>':"");
  $("sub").textContent=M.subtitle;
  $("gen").textContent=M.generated_at;
  $("chlink").innerHTML=M.channel_url?`· Public channel <a href="${esc(M.channel_url)}" target="_blank" rel="noopener">${esc(M.channel)}</a>`:"";
  $("tip").textContent=E.length?E[E.length-1].hash:GENESIS;
  const R=await verifyAll(),S=summary();
  renderKpis(S,R);renderChart();render(R);filters();
  const bad=R.filter(r=>r.link===false||r.hash===false).length,rev=E.filter(e=>e.payload&&e.salt).length;
  const s=$("seal");s.className="seal "+(bad?"bad":"ok");
  s.querySelector(".dot").innerHTML=bad?ICON.warn:ICON.shield;
  s.querySelector("div:last-child").innerHTML=bad
    ?`<b>${bad} problem${bad>1?"s":""} found</b><small>Scroll to the pick marked “Check failed”.</small>`
    :`<b>Chain intact</b><small>${E.length} of ${E.length} links connect · ${rev} of ${rev} reveals match · checked just now in your browser</small>`;
  document.documentElement.dataset.verified=bad?"fail":"ok";
})();
</script>
</body>
</html>
