import { test, expect } from '@playwright/test';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
const require = createRequire(import.meta.url);
const axeSource = readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const html = (name: string) => readFileSync(new URL(`../../${name}`, import.meta.url), 'utf8');
const gate = html('gate.py');
// The policy paperclip/gate.py sends with both pages, and the one file it serves before sign-in.
const headers = { 'Content-Security-Policy': /'Content-Security-Policy'\] = "([^"]+)"/.exec(gate)![1] };
const font = /^FONT_NAME = '([^']+)'$/m.exec(gate)![1];
for (const [name, refused] of [['login.html', false], ['login-refused.html', true]] as const) {
  test(`${name} works under the gate's content policy`, async ({ page }) => {
    const problems: string[] = [];
    page.on('console', message => { if (message.type() === 'error') problems.push(message.text()); });
    await page.route('**/_access/login', route => route.fulfill({ body: html(name), contentType: 'text/html', headers }));
    await page.route(`**/_access/${font}`, route => route.fulfill({ path: fileURLToPath(new URL(`../../${font}`, import.meta.url)), contentType: 'font/woff2' }));
    const loaded: string[] = [];
    page.on('request', request => loaded.push(new URL(request.url()).pathname));
    await page.setViewportSize({ width: 320, height: 640 });
    await page.goto('/_access/login');
    await expect(page.getByRole('heading', { level: 1, name: 'Paperclip' })).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(refused ? 1 : 0);
    if (refused) await expect(page.getByRole('alert')).toHaveText('That is not the secret.');
    await expect(page.getByLabel('Secret')).toBeFocused();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.evaluate(() => document.fonts.ready);
    expect(await page.evaluate(() => [...document.fonts].filter(face => face.status === 'loaded' && face.family === 'Inter').length)).toBe(1);
    expect([...new Set(loaded)].sort()).toEqual([`/_access/${font}`, '/_access/login']);
    const card = (await page.locator('.gds-card').boundingBox())!;
    expect(Math.abs(card.y + card.height / 2 - 320)).toBeLessThanOrEqual(2);
    const radius = (role: 'button' | 'textbox') => (role === 'button' ? page.getByRole('button', { name: 'Open' }) : page.getByLabel('Secret')).evaluate(node => getComputedStyle(node).borderRadius);
    expect([await radius('button'), await radius('textbox')]).toEqual(['8px', '8px']);
    const violations = await page.evaluate(async source => {
      (0, eval)(source);
      return (await (window as unknown as { axe: { run: (v: unknown, o: unknown) => Promise<{ violations: { id: string }[] }> } }).axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] } })).violations.map(v => v.id);
    }, axeSource);
    expect(violations).toEqual([]);
    await page.getByLabel('Secret').fill('typed');
    const sent = page.waitForRequest(request => request.method() === 'POST');
    await page.getByRole('button', { name: 'Open' }).click();
    expect((await sent).postData()).toBe('secret=typed');
    expect(problems).toEqual([]);
  });
}
