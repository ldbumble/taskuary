import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';
import { build } from 'esbuild';

// The owner, 2026-12-21: "it should not be under the solo/dual but next to it with same toggle"
test('Asks first / Runs without asking is the same toggle as Solo / Dual, on its row', async () => {
  const { window } = new JSDOM('<body><div id="app"></div></body>', { url: 'http://localhost/', pretendToBeVisual: true });
  for (const k of ['window', 'document', 'HTMLElement', 'Node', 'Element', 'Event', 'MutationObserver', 'getComputedStyle']) globalThis[k] = window[k];
  const bundle = await build({ stdin: { resolveDir: fileURLToPath(new URL('..', import.meta.url)), loader: 'jsx', contents: `
    import React, { useState } from 'react'; import { createRoot } from 'react-dom/client'; import { flushSync } from 'react-dom';
    import DebatePicker from './src/DebatePicker.jsx'; import YoloSwitch from './src/YoloSwitch.jsx';
    export const seen = [];
    function New() {
      const [on, set] = useState(false);
      const choices = [{ pick: 'cli:claude', model: 'a', label: 'A' }, { pick: 'cli:codex', model: 'b', label: 'B' }];
      return <DebatePicker choices={choices} pair={null} change={() => {}} busy={false} primary={choices[0]}
        beside={<YoloSwitch on={on} onChange={(v) => { seen.push(v); set(v); }} />} />;
    }
    const root = createRoot(document.querySelector('#app')); flushSync(() => root.render(<New />));
    export const close = () => root.unmount();` },
    bundle: true, write: false, format: 'esm', platform: 'browser', jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' }, loader: { '.css': 'empty' } });
  const { close, seen } = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].contents).toString('base64'));
  try {
    const [mode, yolo] = document.querySelectorAll('[role="group"]');
    assert.equal(mode.getAttribute('aria-label'), 'Work mode'); assert.equal(yolo.getAttribute('aria-label'), 'Approvals');
    assert.equal(mode.parentElement, yolo.closest('[data-tq-yolo]').parentElement, 'one row, side by side');
    assert.equal(mode.className, yolo.className, 'the same toggle');
    const pressed = () => [...yolo.querySelectorAll('button')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.textContent);
    assert.deepEqual(pressed(), ['Asks first']);
    [...yolo.querySelectorAll('button')].find(b => b.textContent === 'Runs without asking').click();
    for (let i = 0; i < 50 && pressed()[0] !== 'Runs without asking'; i++) await new Promise(r => setTimeout(r, 10));
    assert.deepEqual(pressed(), ['Runs without asking']); assert.deepEqual(seen, [true]);
  } finally { close(); window.close(); }
});
