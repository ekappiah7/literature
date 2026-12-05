"""Build the JAKBRAIN Consult flyers (HTML and PNG).

Run from this folder:  python build.py
Change SITE below if the site moves to its own domain, then run again.
Needs: pip install qrcode, plus Node with Playwright for the PNG export (export.js).
"""
from pathlib import Path

import qrcode

SITE = "https://jakbrain.pythonanywhere.com"
SITE_SHORT = "jakbrain.pythonanywhere.com"
WHATSAPP = ["+233 54 773 1077", "+233 27 763 0506"]
EMAIL = "jakbrain2121@gmail.com"
W, H = 1080, 1350  # WhatsApp and Instagram portrait

HERE = Path(__file__).resolve().parent


def qr_svg(url, size, colour="#5A0B4D"):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0)
    qr.add_data(url)
    qr.make(fit=True)
    m = qr.get_matrix()
    n = len(m)
    path = "".join(f"M{x},{y}h1v1h-1z" for y, row in enumerate(m) for x, on in enumerate(row) if on)
    return (f'<svg viewBox="0 0 {n} {n}" width="{size}" height="{size}" shape-rendering="crispEdges" '
            f'aria-label="QR code for {url}"><path fill="{colour}" d="{path}"/></svg>')


CSS = """
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;0,900;1,400;1,700&family=DM+Sans:wght@400;500;600;700&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&family=JetBrains+Mono:wght@400;600&display=swap');
*, *::before, *::after { margin: 0; padding: 0; box-sizing: border-box; }
:root {
  --plum: #5A0B4D; --plum-800: #47083D; --plum-600: #6C1A5E;
  --cream: #F6EFDF; --cream-50: #FCF8EF; --cream-200: #ECE1C9;
  --gold: #D4A843; --gold-deep: #A8781A;
  --ink: #1C1119; --ink-600: #5B4855; --mist: #DCC8D2; --mist-400: #B898AD;
}
body { background: #1C1119; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
.preview { width: 100vw; height: 100vh; display: flex; align-items: center; justify-content: center; }
.graphic { width: __W__px; height: __H__px; position: relative; overflow: hidden; background: var(--cream);
  display: flex; flex-direction: column; flex: none; font-family: 'DM Sans', sans-serif; color: var(--ink); }
body.export { background: none; display: block; }
body.export .preview { width: auto; height: auto; display: block; }

/* Plum top: gold geometry, cream type */
.top { flex: none; position: relative; background: var(--plum); color: var(--cream); padding: 70px 76px 58px; overflow: hidden; }
.top::before { content: ""; position: absolute; inset: 0; background-image: radial-gradient(rgba(212,168,67,0.30) 1.4px, transparent 1.4px);
  background-size: 26px 26px; }
.ring { position: absolute; border-radius: 50%; border: 1.5px solid rgba(212,168,67,0.55); }
.ring.a { width: 640px; height: 640px; right: -250px; top: -300px; }
.ring.b { width: 420px; height: 420px; right: -110px; top: -190px; border-color: rgba(212,168,67,0.25); }
.top > *:not(.ring) { position: relative; }
.head { display: flex; justify-content: space-between; align-items: flex-start; }
.wordmark-name { font-family: 'Playfair Display', serif; font-weight: 700; font-size: 50px; line-height: 1; letter-spacing: -0.01em; }
.wordmark-sub { font-weight: 600; font-size: 15px; letter-spacing: 0.42em; text-transform: uppercase; color: var(--mist); margin-top: 10px; }
.seal { width: 190px; height: 190px; border-radius: 50%; background: var(--cream); color: var(--plum); display: flex; flex-direction: column;
  align-items: center; justify-content: center; transform: rotate(-8deg); box-shadow: 0 0 0 12px var(--plum), 0 0 0 13.5px rgba(212,168,67,0.55);
  margin-right: 6px; }
.seal-top { font-weight: 600; font-size: 14px; letter-spacing: 0.24em; text-transform: uppercase; }
.seal-main { font-family: 'Playfair Display', serif; font-weight: 700; font-size: 46px; line-height: 1.05; }
.seal-rule { width: 70px; height: 1.5px; background: var(--plum); margin-top: 6px; }
.eyebrow { display: flex; align-items: center; gap: 16px; font-weight: 600; font-size: 17px; letter-spacing: 0.26em; text-transform: uppercase; }
.eyebrow::before { content: ""; width: 48px; height: 1.5px; background: var(--gold); flex: none; }
.top .eyebrow { margin-top: 34px; }
h1 { font-family: 'Playfair Display', serif; font-weight: 900; font-size: 92px; line-height: 1.0; letter-spacing: -0.03em; margin-top: 26px; }
h1 em { font-style: italic; font-weight: 400; }
.lead { font-family: 'Source Serif 4', serif; font-size: 27px; line-height: 1.45; color: var(--mist); margin-top: 26px; max-width: 860px; }

/* Cream body: plum headings, ink text, deeper gold lines */
.body { flex: 1; min-height: 0; padding: 44px 76px 50px; display: flex; flex-direction: column; position: relative; }
.body .eyebrow { color: var(--plum); font-size: 15px; }
.body .eyebrow::before { background: var(--gold-deep); }
.list { display: grid; grid-template-columns: 1fr 1fr; column-gap: 48px; margin-top: 18px; }
.list div { border-top: 1.5px solid rgba(168,120,26,0.55); padding: 16px 0 15px; display: flex; gap: 16px; align-items: baseline;
  font-weight: 600; font-size: 27px; color: var(--plum); }
.list span { font-family: 'JetBrains Mono', monospace; font-weight: 400; font-size: 17px; color: var(--ink-600); }
.cta { margin-top: auto; display: flex; gap: 40px; align-items: stretch; border-top: 2px solid var(--gold-deep); padding-top: 32px; }
.cta-text { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.url.long { font-size: 25px; }
.aff .top { padding-top: 56px; padding-bottom: 44px; }
.aff .seal { width: 160px; height: 160px; }
.aff .seal-main { font-size: 40px; }
.aff .top .eyebrow { margin-top: 18px; }
.aff h1 { margin-top: 20px; }
.aff h1 { font-size: 84px; }
.aff .lead { font-size: 25px; margin-top: 20px; }
.aff .body { padding-top: 36px; padding-bottom: 40px; }
.aff .stat { padding: 18px 24px; }
.aff .stat b { font-size: 72px; }
.aff .stat p { font-size: 20px; margin-top: 6px; }
.aff .steps { margin: 22px 0 24px; }
.aff .cta { padding-top: 24px; }
.aff .qr { padding: 14px; }
.aff .contacts { padding-top: 14px; }
.cta-label { font-weight: 600; font-size: 15px; letter-spacing: 0.26em; text-transform: uppercase; color: var(--ink-600); }
.url { font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 31px; color: var(--plum); margin-top: 8px; letter-spacing: -0.01em; }
.contacts { display: flex; gap: 40px; margin-top: auto; padding-top: 20px; }
.contacts .v { font-family: 'JetBrains Mono', monospace; font-size: 24px; color: var(--ink); line-height: 1.45; margin-top: 4px; }
.qr { background: var(--cream-50); border: 1.5px solid rgba(168,120,26,0.6); border-radius: 18px; padding: 18px; display: flex;
  flex-direction: column; align-items: center; gap: 10px; flex: none; }
.qr small { font-weight: 600; font-size: 14px; letter-spacing: 0.2em; text-transform: uppercase; color: var(--plum); }
.note { font-family: 'Source Serif 4', serif; font-style: italic; font-size: 19px; color: var(--ink-600); margin-top: 22px; }

/* Affiliate flyer extras */
.stats { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-top: 18px; }
.stat { background: var(--cream-50); border: 1.5px solid rgba(168,120,26,0.6); border-radius: 18px; padding: 22px 26px;
  box-shadow: 0 4px 16px rgba(90,11,77,0.10); }
.stat b { display: block; font-family: 'Playfair Display', serif; font-weight: 900; font-size: 84px; line-height: 1; color: var(--plum); letter-spacing: -0.02em; }
.stat p { font-size: 21px; line-height: 1.35; color: var(--ink); margin-top: 10px; font-weight: 500; }
.steps { display: grid; grid-template-columns: repeat(3, 1fr); column-gap: 30px; margin: 28px 0 30px; }
.steps div { border-top: 1.5px solid rgba(168,120,26,0.55); padding-top: 14px; }
.steps span { font-family: 'JetBrains Mono', monospace; font-size: 16px; color: var(--ink-600); }
.steps strong { display: block; font-size: 25px; color: var(--plum); margin-top: 6px; }
.steps p { font-family: 'Source Serif 4', serif; font-size: 19px; line-height: 1.35; color: var(--ink-600); margin-top: 4px; }

/* Grain, as in the brand graphics guide */
.grain { position: absolute; inset: 0; pointer-events: none; filter: url(#grain); opacity: 0.05; background: #888; mix-blend-mode: multiply; }
""".replace("__W__", str(W)).replace("__H__", str(H))

SCRIPT = """
<svg style="position:absolute;width:0;height:0;overflow:hidden"><defs><filter id="grain">
<feTurbulence type="fractalNoise" baseFrequency="0.65" numOctaves="3" stitchTiles="stitch"/>
<feColorMatrix type="saturate" values="0"/></filter></defs></svg>
<script>
  if (location.hash === '#export') { document.body.classList.add('export'); }
  else {
    function fit() {
      var g = document.getElementById('graphic');
      var s = Math.min(innerWidth / __W__, innerHeight / __H__) * 0.95;
      g.style.transform = 'scale(' + s + ')';
    }
    addEventListener('resize', fit); fit();
  }
</script>
""".replace("__W__", str(W)).replace("__H__", str(H))


def page(title, inner, cls=""):
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>JAKBRAIN Consult · {title}</title><style>{CSS}</style></head>
<body><div class="preview"><div class="graphic {cls}" id="graphic">
{inner}
<div class="grain"></div>
</div></div>{SCRIPT}</body></html>
"""


def top(seal_top, seal_main, eyebrow, headline, lead):
    return f"""<section class="top">
  <div class="ring a"></div><div class="ring b"></div>
  <div class="head">
    <div><div class="wordmark-name">JAKBRAIN</div><div class="wordmark-sub">Consult</div></div>
    <div class="seal"><span class="seal-top">{seal_top}</span><span class="seal-main">{seal_main}</span><span class="seal-rule"></span></div>
  </div>
  <div class="eyebrow">{eyebrow}</div>
  <h1>{headline}</h1>
  <p class="lead">{lead}</p>
</section>"""


def contacts():
    return f"""<div class="contacts">
        <div><div class="cta-label">WhatsApp</div><div class="v">{'<br>'.join(WHATSAPP)}</div></div>
        <div><div class="cta-label">Email</div><div class="v">{EMAIL}</div></div>
      </div>"""


def student_flyer():
    services = ["Topic and proposal", "Literature review", "Methodology and design",
                "Data analysis", "Results and discussion", "Editing and defence prep"]
    items = "".join(f"<div><span>{i:02d}</span>{s}</div>" for i, s in enumerate(services, 1))
    inner = top("Undergrad", "to PhD", "Thesis and project work support",
                "Stuck on your thesis? <em>Let's</em> get it moving.",
                "One-on-one guidance from proposal to defence, so you understand every chapter you submit.")
    inner += f"""
<section class="body">
  <div class="eyebrow">What we help with</div>
  <div class="list">{items}</div>
  <div class="cta">
    <div class="cta-text">
      <div class="cta-label">Book and pay online</div>
      <div class="url">{SITE_SHORT}</div>
      {contacts()}
    </div>
    <div class="qr">{qr_svg(SITE + '/book', 196)}<small>Scan to book</small></div>
  </div>
  <p class="note">Pay with MTN MoMo, Telecel Cash, AirtelTigo Money or card. We coach and give feedback; the work you submit stays yours.</p>
</section>"""
    return page("Thesis and project work support", inner)


def affiliate_flyer():
    inner = top("Paid to", "MoMo", "Affiliate programme",
                "Share a link. <em>Earn</em> on every booking.",
                "Know students working on a thesis or project? Send them your personal link and earn each time they book and pay.")
    inner += f"""
<section class="body">
  <div class="eyebrow">What you earn</div>
  <div class="stats">
    <div class="stat"><b>10%</b><p>of every referred student's first booking, including part payments</p></div>
    <div class="stat"><b>5%</b><p>of their later bookings for 12 months after they first pay</p></div>
  </div>
  <div class="steps">
    <div><span>01</span><strong>Join free</strong><p>Sign up online with your MoMo number.</p></div>
    <div><span>02</span><strong>Share</strong><p>Post your link in class and WhatsApp groups.</p></div>
    <div><span>03</span><strong>Get paid</strong><p>Every month, straight to your MoMo wallet.</p></div>
  </div>
  <div class="cta">
    <div class="cta-text">
      <div class="cta-label">Join at</div>
      <div class="url long">{SITE_SHORT}/partner/join</div>
      {contacts()}
    </div>
    <div class="qr">{qr_svg(SITE + '/partner/join', 170)}<small>Scan to join</small></div>
  </div>
</section>"""
    return page("Affiliate programme", inner, "aff")


def export_pngs():
    import subprocess
    subprocess.run(["node", str(HERE / "export.js")], check=True)


if __name__ == "__main__":
    for name, html in [("thesis-support-flyer", student_flyer()), ("affiliate-flyer", affiliate_flyer())]:
        out = HERE / f"{name}.html"
        out.write_text(html, encoding="utf-8")
        print("made", out.name)
    export_pngs()
