// 投稿HTMLを 1080×1350 の JPEG に書き出す。
// 使い方: node instagram/render.js instagram/posts/002-xxx.html
const path = require('path');
const { chromium } = require('playwright');
(async () => {
  const src = path.resolve(process.argv[2]);
  const out = src.replace(/\.html$/, '.jpg');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1350 } });
  await page.goto('file://' + src, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: out, type: 'jpeg', quality: 92 });
  await browser.close();
  console.log(out);
})();
