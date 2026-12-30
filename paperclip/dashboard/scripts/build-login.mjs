// Writes ../login.html and ../login-refused.html: Login.tsx as static HTML with the GDS rules it uses inlined.
// `--check` fails when the committed files differ. Run `npm run build` first; its stylesheet is the source.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { JSDOM } from 'jsdom';
import postcss from 'postcss';
import { createServer } from 'vite';

const root = new URL('../', import.meta.url);
const assets = new URL('dist/assets/', root);
const stylesheet = readdirSync(assets).filter((name) => name.endsWith('.css')).map((name) => readFileSync(new URL(name, assets), 'utf8')).join('\n');
const vite = await createServer({ root: root.pathname, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error', ssr: { noExternal: [/@sovereignsquad/, /@mantine/] } });
const { Login } = await vite.ssrLoadModule('/src/Login.tsx');

// Selector without the states a static document cannot show, so `:hover` rules stay when their element exists.
const stateless = (selector) => selector
  .replace(/::?(?:hover|active|focus-visible|focus-within|focus|before|after|placeholder|-webkit-[\w-]+|-moz-[\w-]+|autofill|visited)\b/g, '')
  .replace(/:(?:not|where|is)\(\s*\)/g, '').trim() || '*';
function used(document, selector) {
  try { return document.querySelector(stateless(selector)) !== null; } catch { return false; }
}

function inlineCss(document) {
  const provider = [...document.body.querySelectorAll('style')].map((style) => { style.remove(); return style.textContent; });
  const css = postcss.parse([stylesheet, ...provider].join('\n'));
  css.walkAtRules('import', (rule) => rule.remove());
  css.walkAtRules('font-face', (rule) => rule.remove());
  css.walkRules((rule) => {
    if (rule.parent.type === 'atrule' && /keyframes$/.test(rule.parent.name)) return;
    const kept = rule.selectors.filter((selector) => used(document, selector));
    if (kept.length === 0) rule.remove(); else rule.selectors = kept;
  });
  const markup = document.documentElement.outerHTML;
  for (let removed = true; removed;) {
    removed = false;
    const referenced = new Set([...`${css}${markup}`.matchAll(/var\(\s*(--[\w-]+)/g)].map((match) => match[1]));
    css.walkDecls(/^--/, (decl) => { if (!referenced.has(decl.prop)) { decl.remove(); removed = true; } });
  }
  const animations = `${css}`.replace(/@keyframes[^{]+/g, '');
  css.walkAtRules((rule) => { if (/keyframes$/.test(rule.name) && !new RegExp(`animation[^;}]*${rule.params}`).test(animations)) rule.remove(); });
  css.walkComments((comment) => comment.remove());
  for (let empty = true; empty;) {
    empty = false;
    css.walk((node) => { if (node.nodes && node.nodes.length === 0) { node.remove(); empty = true; } });
  }
  return `${css}`;
}

function page(refused) {
  const body = renderToStaticMarkup(createElement(Login, { refused }));
  const { document } = new JSDOM(`<!doctype html><html lang="en" data-mantine-color-scheme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow"><title>Paperclip</title></head><body>${body}</body></html>`).window;
  for (const script of document.querySelectorAll('script')) script.remove();
  const style = document.createElement('style');
  style.textContent = inlineCss(document);
  document.head.append(style);
  return `<!doctype html>\n${document.documentElement.outerHTML}\n`;
}

const check = process.argv.includes('--check');
let stale = false;
for (const [name, refused] of [['login.html', false], ['login-refused.html', true]]) {
  const file = new URL(`../${name}`, root);
  const html = page(refused);
  if (!check) writeFileSync(file, html);
  else if (readFileSync(file, 'utf8') !== html) { stale = true; console.error(`paperclip/${name} is out of date: run npm run login`); }
}
await vite.close();
if (stale) process.exit(1);
