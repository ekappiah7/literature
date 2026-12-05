// Renders an animated HTML graphic to MP4, frame by frame, so every frame is sharp.
// Run: node render_video.js name seconds
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const [name, seconds] = process.argv.slice(2);
const FPS = 30;
(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'frames-'));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.join(__dirname, name + '.html') + '#export');
  await page.waitForLoadState('networkidle');
  await page.evaluate(() => document.fonts.ready);
  const total = Math.round(+seconds * FPS);
  for (let i = 0; i < total; i++) {
    await page.evaluate((ms) => document.getAnimations().forEach((a) => { a.pause(); a.currentTime = ms; }), (i * 1000) / FPS);
    await page.screenshot({ path: path.join(dir, `f${String(i).padStart(4, '0')}.png`), clip: { x: 0, y: 0, width: 1080, height: 1920 } });
  }
  await browser.close();
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', path.join(dir, 'f%04d.png'),
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '17', '-preset', 'slow', '-movflags', '+faststart',
    path.join(__dirname, name + '.mp4')]);
  fs.rmSync(dir, { recursive: true, force: true });
  console.log('saved', name + '.mp4');
})();
