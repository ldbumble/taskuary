import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { build } from 'esbuild';

// A PHONE'S TASK HEAD KEEPS ITS ONE LINE (2026-12-25): the two approvals choices side by side pushed the title, the AI and the X off its edge.
test('slim, the approvals switch is one pill naming how the task runs, both choices behind it, and a choice pressed once', async () => {
  const { window } = new JSDOM('<body><div id="app"></div></body>', { url: 'http://localhost/', pretendToBeVisual: true });
  for (const k of ['window', 'document', 'HTMLElement', 'Node', 'Element', 'Event', 'MutationObserver', 'getComputedStyle', 'DocumentFragment', 'ShadowRoot', 'HTMLInputElement', 'requestAnimationFrame', 'cancelAnimationFrame'].filter((k) => window[k])) globalThis[k] = window[k];
  const bundle = await build({ stdin: { resolveDir: fileURLToPath(new URL('..', import.meta.url)), loader: 'jsx', contents: `
    import React, { useState } from 'react'; import { createRoot } from 'react-dom/client'; import { flushSync } from 'react-dom';
    import YoloSwitch from './src/YoloSwitch.jsx';
    export const seen = [];
    function Head({ slim }) { const [on, set] = useState(false); return <YoloSwitch slim={slim} on={on} onChange={(v) => { seen.push(v); set(v); }} />; }
    const root = createRoot(document.querySelector('#app'));
    export const render = (slim) => flushSync(() => root.render(<Head slim={slim} />));
    render(true);
    export const close = () => root.unmount();` },
    bundle: true, write: false, format: 'esm', platform: 'browser', jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' }, loader: { '.css': 'empty' } });
  const { close, render, seen } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].contents).toString('base64'));
  const until = async (f) => { for (let i = 0; i < 100 && !f(); i++) await new Promise((r) => setTimeout(r, 10)); return f(); };
  const pill = () => document.querySelector('[data-tq-yolo] button'), lines = () => [...document.querySelectorAll('[role="menuitem"]')];
  try {
    assert.equal(document.querySelectorAll('[data-tq-yolo] button').length, 1);
    assert.equal(pill().getAttribute('aria-label'), 'Approvals: Asks first');
    pill().click(); await until(() => lines().length === 2);
    assert.deepEqual(seen, [], 'opening it changes nothing');
    render(false);
    render(true);
    assert.equal(pill().getAttribute('aria-expanded'), 'false', 'changing layouts closes the compact menu');
    assert.equal(lines().length, 0);
    pill().click(); await until(() => lines().length === 2);
    assert.match(lines()[1].textContent, /^Runs without asking.*paying still wait for your press/);
    lines()[1].click(); await until(() => seen.length);
    assert.deepEqual(seen, [true]);
    assert.equal(await until(() => /Runs without asking/.test(pill().getAttribute('aria-label'))), true);
  } finally { close(); window.close(); }
});
