import { chromium } from 'playwright';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { mkdirSync } from 'node:fs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const deckPath = resolve(__dirname, '..', process.argv[2] || 'azure-cis-security.html');
const outDir = resolve(__dirname, 'out');
mkdirSync(outDir, { recursive: true });

const W = 1600, H = 900, SCALE = 2;

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: W, height: H },
  deviceScaleFactor: SCALE,
});

await page.goto('file://' + deckPath, { waitUntil: 'networkidle' });
// Ensure web fonts (Mona Sans / Hubot Sans) are fully loaded before any capture.
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(600);

const count = await page.evaluate(() => document.querySelectorAll('.slide').length);
console.log(`Rendering ${count} slides at ${W * SCALE}x${H * SCALE}...`);

for (let i = 0; i < count; i++) {
  await page.evaluate((n) => window.__deckGo(n, false), i);
  // Let reveal transitions, count-ups, and bar fills fully settle.
  await page.waitForTimeout(2500);
  const num = String(i + 1).padStart(2, '0');
  await page.screenshot({ path: resolve(outDir, `slide-${num}.png`) });
  console.log(`  slide-${num}.png`);
}

await browser.close();
console.log('Done.');
