// Three demo crops and a typeset summary of taskuary/demo.py's TRANSCRIPT.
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
    ['code', 838, 400, []],
  ]) {
    if (process.argv.includes('--code') && key !== 'code') continue;
    const png = clips.length && await readFile(base + '/retina-' + key + '.png');
    if (png && png.readUInt32BE(16) !== 2680) throw Error('Expected a 1340px screenshot at 2x');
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
      .summary { inset:30px; color:#172632; font:17px "Segoe UI",sans-serif; }
      header { padding:22px 30px 17px; border-bottom:1px solid #e6ebee }
      .source { display:flex; align-items:center; gap:9px; color:#556575; font-size:15px; font-weight:600 }
      .summary svg { position:static; width:20px; height:20px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round }
      h1 { font-size:26px; line-height:34px; letter-spacing:-.75px; margin:5px 0 0; font-weight:600 }
      ol { margin:13px 30px; padding:0; position:relative }
      ol:before { content:""; position:absolute; left:14px; top:23px; bottom:23px; width:2px; background:#e2e8ed }
      li { position:relative; height:46px; display:grid; align-items:center; grid-template-columns:44px 142px 1fr }
      i { display:grid; place-items:center; width:30px; height:30px; border-radius:50%; background:#edf3ff; color:#3462aa }
      .fail i { background:#ffebe8; color:#bc4434 }
      .pass i { background:#dcf6eb; color:#117657 }
      b { font-weight:600 }
      li span { color:#465563 }
      code { font:16px Consolas,monospace; color:#465563 }
      footer { position:absolute; bottom:0; left:0; right:0; height:74px; padding:0 30px; background:#edf8f3; color:#174f40; display:flex; align-items:center; gap:14px; border-top:1px solid #d5e9e0; font-weight:600; font-size:19px }
      </style>
      ${key === 'code' ? `<section class="summary">
        <header><div class="source"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2" fill="currentColor"/></svg>GitHub issue #214</div>
          <h1>One missing manager stalls the entire Lakeview import</h1></header>
        <ol>
          <li class="fail"><i><svg viewBox="0 0 24 24"><path d="M7 7l10 10M17 7L7 17"/></svg></i><b>1 test failed</b><code>test_site_without_manager</code></li>
          <li><i><svg viewBox="0 0 24 24"><path d="M8 7l-5 5 5 5m8-10 5 5-5 5M14 4l-4 16"/></svg></i><b>Fix applied</b><span>Skip the affected row and log it once.</span></li>
          <li class="pass"><i><svg viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg></i><b>9 tests passed</b><span>Lakeview syncs again.</span></li>
        </ol>
        <footer><svg viewBox="0 0 24 24"><circle cx="5" cy="5" r="2.5"/><circle cx="5" cy="19" r="2.5"/><circle cx="19" cy="19" r="2.5"/><path d="M5 8v8m14 0v-7q0-4-4-4h-4m3-3-3 3 3 3"/></svg>Push the fix and open a pull request for your review?</footer>
      </section>` : ''}
      ${key === 'post' ? '<svg viewBox="0 0 1024 670"><path d="M337 338h73m-14-6 7 6-7 6" fill="none" stroke="#8be8c5" stroke-width="2"/><circle cx="350" cy="338" r="5" fill="#8be8c5" stroke="#163b47" stroke-width="2"/></svg>' : ''}
      ${clips.map(([x,y,width,height,left,top]) => `<section style="left:${left}px;top:${top}px;width:${width}px;height:${height}px">
        <img style="left:-${x}px;top:-${y}px" src="data:image/png;base64,${png.toString('base64')}"></section>`).join('')}`);
    await page.evaluate(() => Promise.all([...document.images].map(img => img.decode())));
    await page.screenshot({ path: out + '/work-' + key + '.png' });
    await page.screenshot({ path: base + '/preview-' + key + '.png', clip: { x: 0, y: 0, width: w, height: h, scale: 0.5 } });
  }
} finally { await browser.close(); }
