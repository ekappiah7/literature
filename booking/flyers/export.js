// Saves flyer HTML files as sharp PNGs (2x).
// Run: node export.js name:width:height ...   (no arguments exports the two feed flyers)
const { chromium } = require('playwright');
const path = require('path');
const jobs = process.argv.slice(2).length ? process.argv.slice(2)
  : ['thesis-support-flyer:1080:1350', 'affiliate-flyer:1080:1350'];
(async () => {
  const browser = await chromium.launch();
  for (const job of jobs) {
    const [name, w, h] = job.split(':');
    const page = await browser.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(__dirname, name + '.html') + '#export');
    await page.waitForLoadState('networkidle');
    await page.evaluate(() => document.fonts.ready);
    await page.locator('#graphic').screenshot({ path: path.join(__dirname, name + '.png') });
    console.log('saved', name + '.png');
    await page.close();
  }
  await browser.close();
})();
