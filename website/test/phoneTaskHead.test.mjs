import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { build } from 'esbuild';

// WHAT A PHONE'S TASK HEAD HAS NO ROOM FOR IS IN MORE: the task's ref, then the AI at work, which opens its own menu under the same button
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
