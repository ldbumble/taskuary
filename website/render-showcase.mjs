// Capture four close-ups for the README and tour from the demo backend.
// Run with Node 22 from the repository root. See docs/readme/README.md.
import { readFile, mkdir } from 'node:fs/promises';
import { launch } from './browser.mjs';

const base = '.codex-tmp/readme';
const out = 'docs/readme';
await mkdir(out, { recursive: true });
const browser = await launch();
try {
  const page = await browser.newPage();
  // The real app at 1340px wide. Use its pixels for every detail, including the chart and button labels.
  for (const [key, w, h, clips] of [
    ['post', 1024, 670, [[19, 249, 310, 580, 30, 45], [445, 329, 585, 608, 408, 31]]],
    ['dash', 902, 562, [[445, 236, 829, 496, 36, 33]]],
    ['invoice', 926, 462, [[427, 209, 854, 396, 36, 33]]],
    ['code', 916, 512, [[438, 204, 844, 446, 36, 33]]],
  ]) {
    const png = await readFile(base + '/retina-' + key + '.png');
    if (png.readUInt32BE(16) !== 2680) throw Error('Expected a 1340px screenshot at 2x');
    await page.setViewport({ width: w, height: h, deviceScaleFactor: 2 });
    await page.setContent(`<!doctype html><style>
      body { margin:0; height:100vh; background:radial-gradient(ellipse at 17% 0%,#276369,transparent 58%),
        radial-gradient(ellipse at 100% 100%,#285a73,transparent 67%),#10253a }
      body::before { content:""; position:absolute; inset:0;
        background:radial-gradient(#e4fbff2b .65px,transparent 1px) 0 0/13px 13px }
      section {position:absolute; overflow:hidden; border-radius:13px; background:#fff;
        box-shadow:0 1px 0 #ffffffa6 inset,0 16px 40px #05122159,0 0 0 1px #ffffff6b }
      img {position:absolute; width:1340px}
      svg {position:absolute; inset:0; width:100%}
      </style>
      ${key === 'post' ? '<svg viewBox="0 0 1024 670"><path d="M337 338h73m-14-6 7 6-7 6" fill="none" stroke="#8be8c5" stroke-width="2"/><circle cx="350" cy="338" r="5" fill="#8be8c5" stroke="#163b47" stroke-width="2"/></svg>' : ''}
      ${clips.map(([x,y,width,height,left,top]) => `<section style="left:${left}px;top:${top}px;width:${width}px;height:${height}px">
        <img style="left:-${x}px;top:-${y}px" src="data:image/png;base64,${png.toString('base64')}"></section>`).join('')}`);
    await page.evaluate(() => Promise.all([...document.images].map(img => img.decode())));
    await page.screenshot({ path: out + '/work-' + key + '.png' });
    await page.screenshot({ path: base + '/preview-' + key + '.png', clip: { x: 0, y: 0, width: w, height: h, scale: 0.5 } });
  }
} finally { await browser.close(); }
