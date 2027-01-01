import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { build } from 'esbuild';

// WHAT A PHONE'S TASK HEAD HAS NO ROOM FOR IS IN MORE: the task's ref, then its corner buttons by name (the AI is picked in the chat's box)
test('on a phone, More says the ref and lists the buttons', async () => {
  const { window } = new JSDOM('<body><div id="app"></div></body>', { url: 'http://localhost/', pretendToBeVisual: true });
  for (const k of ['window', 'document', 'HTMLElement', 'Node', 'Element', 'Event', 'MutationObserver', 'getComputedStyle', 'DocumentFragment', 'ShadowRoot', 'HTMLInputElement', 'requestAnimationFrame', 'cancelAnimationFrame'].filter((k) => window[k])) globalThis[k] = window[k];
  const bundle = await build({ stdin: { resolveDir: fileURLToPath(new URL('..', import.meta.url)), loader: 'jsx', contents: `
    import React from 'react'; import { createRoot } from 'react-dom/client'; import { flushSync } from 'react-dom';
    import HeadPops from './src/TaskHeadPops.jsx';
    const root = createRoot(document.querySelector('#app'));
    flushSync(() => root.render(<HeadPops slim said="TQ-0007" pops={[{ id: 'ai-used', title: 'AI used', body: 'Tokens' }]} />));
    export const close = () => root.unmount();` },
    bundle: true, write: false, format: 'esm', platform: 'browser', jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' }, loader: { '.css': 'empty' } });
  const { close } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].contents).toString('base64'));
  const until = async (f) => { for (let i = 0; i < 100 && !f(); i++) await new Promise((r) => setTimeout(r, 10)); return f(); };
  const lines = () => [...document.querySelectorAll('[role="menuitem"]')];
  try {
    document.querySelector('[data-tq-head-more]').click(); await until(() => lines().length === 2);
    assert.deepEqual(lines().map((e) => e.textContent), ['TQ-0007', 'AI used']);
    assert.equal(lines()[0].getAttribute('aria-disabled'), 'true', 'the ref is read, not pressed');
    lines()[1].click(); assert.ok(await until(() => document.querySelector('[data-tq-head-pop-body="ai-used"]')), 'its button opens it');
  } finally { close(); window.close(); }
});
