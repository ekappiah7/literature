"""Build the 1080 x 1920 JAKBRAIN graphics: two WhatsApp Status designs and two TikTok designs.

Run from this folder:  python build_vertical.py
WhatsApp Status: the top 200px (progress bar, name) and bottom 240px (reply bar) are kept clear.
TikTok: key content stays inside x 70 to 930 and y 170 to 1440, clear of the side buttons and caption.
"""
import subprocess
from pathlib import Path

from build import SITE_SHORT, WHATSAPP

W, H = 1080, 1920
HERE = Path(__file__).resolve().parent

BASE = """
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;0,900;1,400;1,700;1,900&family=DM+Sans:wght@400;500;600;700&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&family=JetBrains+Mono:wght@400;600&display=swap');
*, *::before, *::after { margin: 0; padding: 0; box-sizing: border-box; }
:root {
  --plum: #5A0B4D; --plum-800: #47083D; --plum-900: #33052C; --plum-600: #6C1A5E;
  --cream: #F6EFDF; --cream-50: #FCF8EF; --cream-200: #ECE1C9;
  --gold: #D4A843; --gold-deep: #A8781A;
  --ink: #1C1119; --ink-600: #5B4855; --mist: #DCC8D2;
}
body { background: #1C1119; min-height: 100vh; display: flex; align-items: center; justify-content: center; overflow: hidden; }
.preview { width: 100vw; height: 100vh; display: flex; align-items: center; justify-content: center; }
.graphic { width: 1080px; height: 1920px; position: relative; overflow: hidden; flex: none; font-family: 'DM Sans', sans-serif; }
body.export { background: none; display: block; }
body.export .preview { width: auto; height: auto; display: block; }
.graphic > * { position: relative; }
.graphic > .abs { position: absolute; }
.dots { position: absolute; inset: 0; background-image: radial-gradient(rgba(212,168,67,0.28) 1.4px, transparent 1.4px); background-size: 28px 28px; }
.ring { position: absolute; border-radius: 50%; border: 1.5px solid rgba(212,168,67,0.5); }
.wm-name { font-family: 'Playfair Display', serif; font-weight: 700; font-size: 46px; line-height: 1; }
.wm-sub { font-weight: 600; font-size: 14px; letter-spacing: 0.42em; text-transform: uppercase; margin-top: 9px; }
.eyebrow { display: flex; align-items: center; gap: 16px; font-weight: 600; font-size: 19px; letter-spacing: 0.26em; text-transform: uppercase; }
.eyebrow::before { content: ""; width: 52px; height: 1.5px; background: var(--gold); flex: none; }
.mono { font-family: 'JetBrains Mono', monospace; }
.grain { position: absolute; inset: 0; pointer-events: none; filter: url(#grain); opacity: 0.05; background: #888; mix-blend-mode: multiply; }
"""

SCRIPT = """
<svg style="position:absolute;width:0;height:0;overflow:hidden"><defs><filter id="grain">
<feTurbulence type="fractalNoise" baseFrequency="0.65" numOctaves="3" stitchTiles="stitch"/>
<feColorMatrix type="saturate" values="0"/></filter></defs></svg>
<script>
  if (location.hash === '#export') { document.body.classList.add('export'); }
  else {
    function fit() {
      var g = document.getElementById('graphic');
      g.style.transform = 'scale(' + Math.min(innerWidth / 1080, innerHeight / 1920) * 0.95 + ')';
    }
    addEventListener('resize', fit); fit();
  }
</script>
"""

TICK = ('<svg viewBox="0 0 24 24" width="34" height="34"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" '
        'stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def page(title, css, inner):
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>JAKBRAIN Consult · {title}</title><style>{BASE}{css}</style></head>
<body><div class="preview"><div class="graphic" id="graphic">
{inner}
<div class="grain"></div>
</div></div>{SCRIPT}</body></html>
"""


# 1. WhatsApp Status, students: a "which one is you?" checklist on cream, plum panel to act on
STATUS_THESIS_CSS = """
.graphic { background: var(--cream); color: var(--ink); }
.st-head { padding: 214px 80px 0; display: flex; justify-content: space-between; align-items: center; color: var(--plum); }
.st-head .wm-sub { color: var(--ink-600); }
.badge { border: 1.5px solid var(--gold-deep); border-radius: 999px; padding: 12px 24px; font-weight: 600; font-size: 18px;
  letter-spacing: 0.16em; text-transform: uppercase; color: var(--plum); }
.st-title { padding: 70px 80px 0; }
.st-title .eyebrow { color: var(--plum); }
.st-title .eyebrow::before { background: var(--gold-deep); }
.st-title h1 { font-family: 'Playfair Display', serif; font-weight: 900; font-size: 112px; line-height: 0.98; letter-spacing: -0.03em;
  color: var(--plum); margin-top: 26px; }
.st-title h1 em { font-weight: 400; }
.checks { padding: 44px 80px 0; }
.check { display: flex; align-items: center; gap: 28px; border-top: 1.5px solid rgba(168,120,26,0.55); padding: 25px 0; }
.check:last-child { border-bottom: 1.5px solid rgba(168,120,26,0.55); }
.box { width: 58px; height: 58px; border-radius: 14px; background: var(--plum); color: var(--cream); flex: none;
  display: flex; align-items: center; justify-content: center; }
.check p { font-size: 37px; font-weight: 600; color: var(--ink); line-height: 1.2; }
.check p span { font-family: 'Source Serif 4', serif; font-style: italic; font-weight: 400; color: var(--ink-600); }
.panel { position: absolute; left: 0; right: 0; bottom: 0; height: 600px; background: var(--plum); color: var(--cream);
  border-radius: 56px 56px 0 0; padding: 62px 80px 0; overflow: hidden; }
.panel > *:not(.ring):not(.dots) { position: relative; }
.panel .dots { opacity: 0.6; }
.panel h2 { font-family: 'Playfair Display', serif; font-weight: 700; font-size: 58px; line-height: 1.08; letter-spacing: -0.01em; }
.panel h2 em { font-weight: 400; }
.panel .url { font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 37px; margin-top: 28px;
  background: var(--cream); color: var(--plum); display: inline-block; padding: 14px 24px; border-radius: 14px; }
.panel .row { display: flex; gap: 46px; margin-top: 26px; font-size: 25px; color: var(--mist); }
.panel .row b { color: var(--cream); font-family: 'JetBrains Mono', monospace; font-weight: 400; font-size: 27px; }
.reply { position: absolute; right: 80px; bottom: 270px; display: flex; align-items: center; gap: 12px; font-weight: 600; font-size: 22px;
  letter-spacing: 0.14em; text-transform: uppercase; color: var(--cream); }
.reply::before { content: ""; width: 40px; height: 1.5px; background: var(--gold); }
"""


def status_thesis():
    items = [
        ("Topic not approved yet?", ""),
        ("Literature review going in circles?", ""),
        ("Methodology chapter returned?", ""),
        ("Data collected, but no idea how to analyse it?", ""),
        ("Defence date fixed", " and nerves rising?"),
    ]
    checks = "".join(f'<div class="check"><div class="box">{TICK}</div><p>{a}<span>{b}</span></p></div>' for a, b in items)
    inner = f"""
<div class="st-head">
  <div><div class="wm-name">JAKBRAIN</div><div class="wm-sub">Consult</div></div>
  <div class="badge">Undergrad to PhD</div>
</div>
<div class="st-title">
  <div class="eyebrow">Thesis and project work</div>
  <h1>Which one is <em>you</em> right now?</h1>
</div>
<div class="checks">{checks}</div>
<div class="panel abs">
  <div class="dots"></div>
  <div class="ring" style="width:520px;height:520px;right:-200px;top:-260px"></div>
  <h2>One-on-one help, <em>so you understand</em> every chapter you submit.</h2>
  <div class="url">{SITE_SHORT}</div>
  <div class="row"><div>WhatsApp<br><b>{WHATSAPP[0]}</b></div><div>or<br><b>{WHATSAPP[1]}</b></div></div>
</div>
<div class="reply abs">Reply to ask</div>
"""
    return page("WhatsApp Status, thesis support", STATUS_THESIS_CSS, inner)


# 2. WhatsApp Status, affiliates: plum, one giant number, cream step cards
STATUS_AFF_CSS = """
.graphic { background: var(--plum); color: var(--cream); }
.sa-head { padding: 214px 80px 0; }
.sa-head .wm-sub { color: var(--mist); }
.sa-big { padding: 130px 80px 0; }
.sa-big .eyebrow { color: var(--cream); }
.earn { font-family: 'Playfair Display', serif; font-style: italic; font-weight: 400; font-size: 96px; line-height: 1; margin-top: 50px; }
.num { font-family: 'Playfair Display', serif; font-weight: 900; font-size: 380px; line-height: 0.82; letter-spacing: -0.05em; margin-top: -78px; }
.num small { font-size: 210px; letter-spacing: -0.02em; }
.sa-lead { font-family: 'Source Serif 4', serif; font-size: 36px; line-height: 1.4; color: var(--mist); margin-top: 34px; max-width: 880px; }
.sa-lead b { color: var(--cream); font-weight: 600; }
.cards { padding: 76px 80px 0; display: grid; gap: 18px; }
.card { background: var(--cream); color: var(--plum); border-radius: 22px; padding: 24px 30px; display: flex; align-items: center; gap: 26px; }
.card .n { font-family: 'JetBrains Mono', monospace; font-size: 22px; color: var(--ink-600); flex: none; }
.card strong { font-size: 34px; font-weight: 700; }
.card span { font-family: 'Source Serif 4', serif; font-size: 27px; color: var(--ink-600); margin-left: 6px; }
.sa-join { padding: 60px 80px 0; }
.sa-join .lbl { font-weight: 600; font-size: 19px; letter-spacing: 0.26em; text-transform: uppercase; color: var(--mist); }
.sa-join .url { font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 36px; margin-top: 12px;
  border-bottom: 2px solid var(--gold); padding-bottom: 12px; display: inline-block; }
.sa-join .hint { font-size: 25px; color: var(--mist); margin-top: 18px; }
"""


def status_affiliate():
    inner = f"""
<div class="dots" style="opacity:.55"></div>
<div class="ring abs" style="width:900px;height:900px;right:-430px;top:420px"></div>
<div class="ring abs" style="width:620px;height:620px;right:-290px;top:560px;border-color:rgba(212,168,67,.25)"></div>
<div class="sa-head"><div class="wm-name">JAKBRAIN</div><div class="wm-sub">Consult</div></div>
<div class="sa-big">
  <div class="eyebrow">Affiliate programme</div>
  <div class="earn">Earn</div>
  <div class="num">10<small>%</small></div>
  <p class="sa-lead">of every first booking your link brings in. Then <b>5% of their later bookings for 12 months.</b></p>
</div>
<div class="cards">
  <div class="card"><span class="n">01</span><div><strong>Join free</strong><span>with your MoMo number</span></div></div>
  <div class="card"><span class="n">02</span><div><strong>Share your link</strong><span>in class groups</span></div></div>
  <div class="card"><span class="n">03</span><div><strong>Get paid monthly</strong><span>to your MoMo</span></div></div>
</div>
<div class="sa-join">
  <div class="lbl">Join at</div>
  <div class="url">{SITE_SHORT}/partner/join</div>
  <div class="hint">Or reply JOIN to this status and we will send you the link.</div>
</div>
"""
    return page("WhatsApp Status, affiliate programme", STATUS_AFF_CSS, inner)


# 3. TikTok, students: a big hook in deep plum with a cream highlighter, service chips, "link in bio"
TT_THESIS_CSS = """
.graphic { background: var(--plum-900); color: var(--cream); }
.glow { position: absolute; width: 1400px; height: 1400px; left: -500px; top: 200px; border-radius: 50%;
  background: radial-gradient(circle, rgba(108,26,94,0.9) 0%, rgba(51,5,44,0) 62%); }
.tt-tag { position: absolute; left: 70px; top: 180px; display: flex; align-items: center; gap: 14px; }
.tt-tag .dot { width: 14px; height: 14px; border-radius: 50%; background: var(--gold); }
.tt-tag span { font-weight: 700; font-size: 24px; letter-spacing: 0.24em; text-transform: uppercase; }
.flow { position: absolute; left: 70px; right: 150px; top: 290px; display: flex; flex-direction: column; align-items: flex-start; }
.hook { font-family: 'Playfair Display', serif; font-weight: 900; font-size: 120px; line-height: 1.0; letter-spacing: -0.035em; }
.mark { display: inline-block; background: var(--cream); color: var(--plum); padding: 6px 26px 22px; border-radius: 18px; font-style: italic;
  line-height: 1.0; margin: 22px 0 18px; transform: rotate(-1.5deg); box-shadow: 0 14px 34px rgba(0,0,0,0.3); }
.answer { margin-top: 56px; }
.answer p { font-family: 'Source Serif 4', serif; font-size: 44px; line-height: 1.32; color: var(--mist); }
.answer p b { color: var(--cream); font-weight: 600; }
.rule { width: 120px; height: 2px; background: var(--gold); margin-bottom: 34px; }
.chips { margin-top: 34px; display: flex; flex-wrap: wrap; gap: 14px; }
.chip { border: 1.5px solid rgba(212,168,67,0.7); border-radius: 999px; padding: 12px 24px; font-weight: 600; font-size: 25px; }
.bio { margin-top: 40px; display: flex; align-items: center; gap: 18px; background: var(--cream);
  color: var(--plum); border-radius: 999px; padding: 18px 34px 18px 30px; font-weight: 700; font-size: 32px; }
.bio svg { flex: none; }
.foot { position: absolute; left: 70px; right: 70px; bottom: 60px; display: flex; justify-content: space-between; align-items: flex-end;
  color: var(--mist); opacity: 0.8; }
"""


def tiktok_thesis():
    chips = "".join(f'<span class="chip">{c}</span>' for c in
                    ["Proposal", "Literature review", "Methodology", "Data analysis", "Results", "Defence prep"])
    arrow = ('<svg viewBox="0 0 24 24" width="30" height="30"><path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" '
             'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    inner = f"""
<div class="glow abs"></div>
<div class="dots" style="opacity:.35"></div>
<div class="ring abs" style="width:760px;height:760px;right:-380px;top:-300px"></div>
<div class="tt-tag abs"><span class="dot"></span><span>JAKBRAIN Consult</span></div>
<div class="flow abs">
<div class="hook"><span class="l1">Supervisor said</span><br><span class="mark">&ldquo;redo chapter three&rdquo;</span><br><span class="l3">again?</span></div>
<div class="answer"><div class="rule"></div>
  <p>We won't write it for you. <b>We sit with you until you can fix it yourself,</b> from proposal to defence.</p></div>
<div class="chips">{chips}</div>
<div class="bio">Book a session: link in bio {arrow}</div>
</div>
<div class="foot abs"><div><div class="wm-name" style="font-size:38px;color:var(--cream)">JAKBRAIN</div>
  <div class="wm-sub">Consult</div></div><div class="mono" style="font-size:22px">Undergrad to PhD</div></div>
"""
    return page("TikTok, thesis support", TT_THESIS_CSS, inner)


# 4. TikTok, affiliates: cream, a chat thread that ends in a commission notification
TT_AFF_CSS = """
.graphic { background: var(--cream); color: var(--ink); }
.tt-tag { position: absolute; left: 70px; top: 180px; display: flex; align-items: center; gap: 14px; color: var(--plum); }
.tt-tag .dot { width: 14px; height: 14px; border-radius: 50%; background: var(--gold-deep); }
.tt-tag span { font-weight: 700; font-size: 24px; letter-spacing: 0.24em; text-transform: uppercase; }
.hook { position: absolute; left: 70px; right: 150px; top: 270px; font-family: 'Playfair Display', serif; font-weight: 900;
  font-size: 112px; line-height: 1.0; letter-spacing: -0.035em; color: var(--plum); }
.hook em { font-weight: 400; }
.chat { position: absolute; left: 70px; right: 150px; top: 690px; display: flex; flex-direction: column; gap: 22px; }
.who { font-weight: 600; font-size: 21px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ink-600); margin-bottom: 8px; }
.bubble { max-width: 700px; padding: 24px 30px; font-size: 33px; line-height: 1.32; border-radius: 30px; }
.in { align-self: flex-start; background: var(--cream-50); border: 1.5px solid rgba(168,120,26,0.55); border-bottom-left-radius: 8px; }
.out { align-self: flex-end; background: var(--plum); color: var(--cream); border-bottom-right-radius: 8px; text-align: left; }
.out .link { display: block; font-family: 'JetBrains Mono', monospace; font-size: 24px; color: var(--mist); margin-top: 10px; }
.right { align-self: flex-end; text-align: right; }
.notify { position: absolute; left: 70px; right: 150px; top: 1168px; background: var(--cream-50); border-radius: 26px;
  border: 1.5px solid var(--gold-deep); box-shadow: 0 10px 30px rgba(90,11,77,0.16); padding: 24px 28px; display: flex; gap: 22px; align-items: center; }
.coin { width: 74px; height: 74px; border-radius: 50%; background: var(--plum); color: var(--cream); flex: none; display: flex;
  align-items: center; justify-content: center; font-family: 'Playfair Display', serif; font-weight: 900; font-size: 30px; }
.notify b { display: block; font-size: 31px; color: var(--plum); }
.notify span { font-size: 24px; color: var(--ink-600); }
.bio { position: absolute; left: 70px; top: 1355px; display: flex; align-items: center; gap: 18px; background: var(--plum);
  color: var(--cream); border-radius: 999px; padding: 18px 34px 18px 30px; font-weight: 700; font-size: 32px; }
.foot { position: absolute; left: 70px; right: 70px; bottom: 60px; display: flex; justify-content: space-between; align-items: flex-end;
  color: var(--ink-600); }
"""


def tiktok_affiliate():
    arrow = ('<svg viewBox="0 0 24 24" width="30" height="30"><path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" '
             'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    inner = f"""
<div class="ring abs" style="width:760px;height:760px;right:-380px;top:-300px;border-color:rgba(168,120,26,.45)"></div>
<div class="tt-tag abs"><span class="dot"></span><span>JAKBRAIN Consult</span></div>
<div class="hook abs"><span class="l1">Your group chat could be paying</span> <em>you.</em></div>
<div class="chat abs">
  <div class="msg1"><div class="who">Classmate</div>
    <div class="bubble in">Please who knows someone who can help me with chapter three? My defence is close.</div></div>
  <div class="right msg2"><div class="who">You</div>
    <div class="bubble out">Try JAKBRAIN Consult, they coach you through it.<span class="link">jakbrain.pythonanywhere.com/r/YOU</span></div></div>
</div>
<div class="notify abs"><div class="coin">10%</div><div><b>Commission earned</b><span>Paid to your MoMo wallet every month</span></div></div>
<div class="bio abs">Join free: link in bio {arrow}</div>
<div class="foot abs"><div><div class="wm-name" style="font-size:38px;color:var(--plum)">JAKBRAIN</div>
  <div class="wm-sub">Consult</div></div><div class="mono" style="font-size:22px">Affiliate programme</div></div>
"""
    return page("TikTok, affiliate programme", TT_AFF_CSS, inner)


if __name__ == "__main__":
    builds = [("status-thesis-support", status_thesis()), ("status-affiliate", status_affiliate()),
              ("tiktok-thesis-support", tiktok_thesis()), ("tiktok-affiliate", tiktok_affiliate())]
    for name, html in builds:
        (HERE / f"{name}.html").write_text(html, encoding="utf-8")
        print("made", name + ".html")
    subprocess.run(["node", str(HERE / "export.js")] + [f"{n}:{W}:{H}" for n, _ in builds], check=True)
