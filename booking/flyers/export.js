// Saves each flyer HTML as a sharp PNG (2x). Run: node export.js
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1350 }, deviceScaleFactor: 2 });
  for (const name of ['thesis-support-flyer', 'affiliate-flyer']) {
    await page.goto('file://' + path.join(__dirname, name + '.html') + '#export');
    await page.waitForLoadState('networkidle');
    await page.evaluate(() => document.fonts.ready);
    await page.locator('#graphic').screenshot({ path: path.join(__dirname, name + '.png') });
    console.log('saved', name + '.png');
  }
  await browser.close();
})();
