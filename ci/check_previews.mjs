// Check the generated, self-contained HTML pages in an actual headless browser.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const root = path.resolve(process.argv[2] || '');
const report = JSON.parse(await fs.readFile(path.join(root, 'report.json'), 'utf8'));
assert.equal(report.status, 'passed');
assert.equal(report.cases.length, 3);
const require = createRequire(path.resolve(process.env.GPVIEW_PLAYWRIGHT_ROOT || '.', 'package.json'));
const { chromium } = require('playwright');
const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.GPVIEW_CHROMIUM_EXECUTABLE || undefined,
  args: ['--no-sandbox', '--disable-dev-shm-usage'],
});
try {
  for (const item of report.cases) {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('http://**/*', route => route.abort());
    await page.route('https://**/*', route => route.abort());
    await page.goto(pathToFileURL(path.join(root, item.preview)).href);
    await page.locator('#stage svg').waitFor();
    assert(await page.locator('#stage svg circle').count() > 0, `${item.molecule}: atoms missing`);
    assert(await page.locator('#stage svg polygon').count() > 0, `${item.molecule}: isosurface missing`);
    assert(Number(await page.locator('#level').getAttribute('max')) > 0, `${item.molecule}: no level choices`);
    const initialSurface = await page.locator('#stage').innerHTML();
    await page.locator('#level').evaluate(slider => {
      slider.value = '0';
      slider.dispatchEvent(new Event('input', { bubbles: true }));
    });
    assert.notEqual(await page.locator('#stage').innerHTML(), initialSurface, `${item.molecule}: level does not change the surface`);
    await page.locator('#flat').click();
    assert(await page.locator('#stage svg circle').count() > 0);
    assert(await page.locator('#flat').evaluate(button => button.classList.contains('on')));
    await page.locator('#solid').click();
    assert(await page.locator('#solid').evaluate(button => button.classList.contains('on')));
    const atom = page.locator('#stage circle[data-atom="0"]');
    const radius = Number(await atom.getAttribute('r'));
    await page.locator('#in').click();
    assert(Number(await atom.getAttribute('r')) > radius, `${item.molecule}: zoom does not enlarge atoms`);
    await page.locator('#reset').click();
    assert.equal(Number(await atom.getAttribute('r')), radius, `${item.molecule}: reset does not restore zoom`);
    await page.setViewportSize({ width: 390, height: 844 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${item.molecule}: mobile overflow`);
    await page.screenshot({ path: path.join(root, item.molecule, 'preview.png') });
    assert.deepEqual(errors, [], `${item.molecule}: browser errors`);
    await page.close();
    console.log(`Browser preview passed: ${item.molecule}`);
  }
} finally {
  await browser.close();
}
