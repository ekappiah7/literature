"""Build animated TikTok videos (1080 x 1920, 30 fps MP4) from the two TikTok graphics.

Run from this folder:  python build_tiktok_video.py
Each video plays its reveal in about 5 seconds, then holds so people can read it.
Needs ffmpeg, plus Node with Playwright (render_video.js).
"""
import subprocess
from pathlib import Path

import build_vertical as bv

HERE = Path(__file__).resolve().parent

KEYFRAMES = """
@keyframes rise { from { opacity: 0; transform: translateY(70px); } to { opacity: 1; transform: none; } }
@keyframes fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes pop { 0% { opacity: 0; transform: scale(0.6); } 70% { opacity: 1; transform: scale(1.06); } 100% { transform: scale(1); } }
@keyframes breathe { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.045); } }
@keyframes nudge { 0%, 100% { transform: translateX(0); } 50% { transform: translateX(9px); } }
@keyframes drift { from { transform: translate(0, 0); } to { transform: translate(160px, -120px); } }
"""

THESIS_ANIM = KEYFRAMES + """
@keyframes stamp { 0% { opacity: 0; transform: rotate(-14deg) scale(1.7); } 60% { opacity: 1; transform: rotate(-0.5deg) scale(0.96); }
  100% { opacity: 1; transform: rotate(-1.5deg) scale(1); } }
@keyframes grow { from { width: 0; } to { width: 120px; } }
.hook .l1, .hook .l3 { display: inline-block; }
.glow { animation: fade 1.2s ease-out both, drift 12s linear both; }
.tt-tag { animation: fade .6s .2s both; }
.hook .l1 { animation: rise .7s .4s cubic-bezier(.2,.8,.2,1) both; }
.mark { animation: stamp .7s 1.1s cubic-bezier(.3,1.4,.5,1) both; }
.hook .l3 { animation: rise .6s 1.8s cubic-bezier(.2,.8,.2,1) both; }
.rule { animation: grow .6s 2.3s ease-out both; }
.answer p { animation: rise .7s 2.5s cubic-bezier(.2,.8,.2,1) both; }
.chip { animation: pop .45s both; }
.chip:nth-child(1) { animation-delay: 3.1s; } .chip:nth-child(2) { animation-delay: 3.2s; } .chip:nth-child(3) { animation-delay: 3.3s; }
.chip:nth-child(4) { animation-delay: 3.4s; } .chip:nth-child(5) { animation-delay: 3.5s; } .chip:nth-child(6) { animation-delay: 3.6s; }
.bio { transform-origin: left center; animation: pop .6s 4.0s both, breathe 1.6s 4.8s ease-in-out infinite; }
.bio svg { animation: nudge 1s 4.8s ease-in-out infinite; }
.foot { animation: fade .8s 4.4s both; }
"""

AFF_ANIM = KEYFRAMES + """
@keyframes slideL { from { opacity: 0; transform: translateX(-90px); } to { opacity: 1; transform: none; } }
@keyframes slideR { from { opacity: 0; transform: translateX(90px); } to { opacity: 1; transform: none; } }
@keyframes drop { 0% { opacity: 0; transform: translateY(-60px) scale(0.92); } 60% { opacity: 1; transform: translateY(10px) scale(1.01); }
  100% { opacity: 1; transform: none; } }
@keyframes stamp { 0% { opacity: 0; transform: rotate(-10deg) scale(1.8); } 100% { opacity: 1; transform: none; } }
@keyframes flip { from { transform: rotateY(0); } to { transform: rotateY(360deg); } }
@keyframes glowring { 0%, 100% { box-shadow: 0 10px 30px rgba(90,11,77,0.16); } 50% { box-shadow: 0 10px 44px rgba(168,120,26,0.45); } }
.hook .l1, .hook em { display: inline-block; }
.tt-tag { animation: fade .6s .1s both; }
.hook .l1 { animation: rise .8s .3s cubic-bezier(.2,.8,.2,1) both; }
.hook em { transform-origin: left bottom; animation: stamp .6s 1.2s cubic-bezier(.3,1.4,.5,1) both; }
.msg1 { animation: slideL .6s 2.0s cubic-bezier(.2,.8,.2,1) both; }
.msg2 { animation: slideR .6s 3.0s cubic-bezier(.2,.8,.2,1) both; }
.notify { animation: drop .8s 4.0s cubic-bezier(.2,.8,.2,1) both, glowring 2s 5s ease-in-out infinite; }
.coin { animation: flip 1s 4.5s ease-in-out both; }
.bio { transform-origin: left center; animation: pop .6s 5.0s both, breathe 1.6s 5.8s ease-in-out infinite; }
.bio svg { animation: nudge 1s 5.8s ease-in-out infinite; }
.foot { animation: fade .8s 5.3s both; }
"""


def animated(html, css):
    return html.replace("</style>", css + "</style>", 1)


if __name__ == "__main__":
    jobs = [("tiktok-thesis-support-animated", animated(bv.tiktok_thesis(), THESIS_ANIM), 10),
            ("tiktok-affiliate-animated", animated(bv.tiktok_affiliate(), AFF_ANIM), 11)]
    for name, html, seconds in jobs:
        (HERE / f"{name}.html").write_text(html, encoding="utf-8")
        print("made", name + ".html")
        subprocess.run(["node", str(HERE / "render_video.js"), name, str(seconds)], check=True)
