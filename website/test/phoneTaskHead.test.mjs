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

// ...and what the row has no room for is in More: the task's ref, then the AI at work, which opens its own menu under the same button
test('on a phone, More says the ref and changes the AI', async () => {
  const { window } = new JSDOM('<body><div id="app"></div></body>', { url: 'http://localhost/', pretendToBeVisual: true });
  for (const k of ['window', 'document', 'HTMLElement', 'Node', 'Element', 'Event', 'MutationObserver', 'getComputedStyle', 'DocumentFragment', 'ShadowRoot', 'HTMLInputElement', 'requestAnimationFrame', 'cancelAnimationFrame'].filter((k) => window[k])) globalThis[k] = window[k];
  const bundle = await build({ stdin: { resolveDir: fileURLToPath(new URL('..', import.meta.url)), loader: 'jsx', contents: `
    import React, { useRef } from 'react'; import { createRoot } from 'react-dom/client'; import { flushSync } from 'react-dom';
    import HeadPops from './src/TaskHeadPops.jsx';
    export const seen = [];
    function Head() { const btn = useRef(null);
      return <HeadPops slim btn={btn} said="TQ-0007" acts={[{ id: 'ai', title: 'Change AI', press: () => seen.push(btn.current?.dataset.tqHeadMore) }]} pops={[{ id: 'ai-used', title: 'AI used', body: 'Tokens' }]} />; }
    const root = createRoot(document.querySelector('#app')); flushSync(() => root.render(<Head />));
    export const close = () => root.unmount();` },
    bundle: true, write: false, format: 'esm', platform: 'browser', jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' }, loader: { '.css': 'empty' } });
  const { close, seen } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].contents).toString('base64'));
  const until = async (f) => { for (let i = 0; i < 100 && !f(); i++) await new Promise((r) => setTimeout(r, 10)); return f(); };
  const lines = () => [...document.querySelectorAll('[role="menuitem"]')];
  try {
    document.querySelector('[data-tq-head-more]').click(); await until(() => lines().length === 3);
    assert.deepEqual(lines().map((e) => e.textContent), ['TQ-0007', 'Change AI', 'AI used']);
    assert.equal(lines()[0].getAttribute('aria-disabled'), 'true', 'the ref is read, not pressed');
    lines()[1].click(); await until(() => seen.length);
    assert.deepEqual(seen, [''], 'its menu has the More button to open under');
  } finally { close(); window.close(); }
});
