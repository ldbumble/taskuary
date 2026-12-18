// Six fictional arrivals from taskuary/demo.py, condensed for the README.
import { launch } from './browser.mjs';
import { mkdir } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';

const browser = await launch();
try {
  const page = await browser.newPage();
  await mkdir('.codex-tmp/readme', {recursive:true});

  const colors = ['#9dc6ff','#6ce2bc','#ffcd88','#bfbbd8'];
  const rows = [
    [0,'MAIL','The auditors need two reports.'],
    [1,'MAIL','Why are we short by 4,180?'],
    [0,'MAIL','Add the fixed asset register.'],
    [2,'WHATSAPP','Can you resend the Q3 numbers?'],
    [0,'MAIL','They need everything by the 15th.'],
    [3,'TEAMS','Thanks! That fixed it.'],
  ];
  const routes = [
    ['Year-end audit', 'Three messages, one deadline on the 15th.', 'Gathered both reports and the asset register.', 'Send the audit files'],
    ['Reconcile the accounts', 'Investigate the 4,180 gap.', 'Matched four transfers to the missing 4,180.', 'Send the explanation'],
    ['Q3 numbers', 'Sam wants another copy.', 'Drafted a WhatsApp reply with the figures.', 'Reply to Sam'],
    ['FYI &middot; Issue resolved', 'No task or approval needed.'],
  ];
  const curves = rows.map(([k],i)=>{
    const y=81+50*i, end=93+76*k;
    return `<path d="M388 ${y} C430 ${y} 426 ${end} 468 ${end}" fill="none" stroke="${colors[k]}" stroke-width="2"/>
      <circle cx="388" cy="${y}" r="4" fill="${colors[k]}"/><circle cx="468" cy="${end}" r="4" fill="${colors[k]}"/>`;
  });
  const heading = (n,text)=>`<h2><span>0${n}</span>${text}</h2>`;
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}
    body{margin:0;background:radial-gradient(ellipse at 85% 30%,#163d40,transparent 65%),#111f30;color:white;font:15px "Segoe UI",sans-serif}
    main{position:relative;padding:20px 24px 24px;background-image:radial-gradient(#a5d4de1a .7px, transparent 1px);background-size:16px 16px}
    header,footer{display:grid;grid-template-columns:364px 1fr;column-gap:80px}
    svg{position:absolute;inset:0;pointer-events:none}
    h2{margin:0 0 14px;font-size:19px;line-height:24px;font-weight:600;letter-spacing:-.35px;display:flex;gap:10px;align-items:center}
    span{color:#83e4cc;font:600 13px monospace}
    article,section,aside{border-radius:10px;display:flex;justify-content:center;flex-direction:column}
    article{height:46px;flex-direction:row;justify-content:flex-start;align-items:center;gap:8px;padding:0 10px;color:#f1f6fc;font-weight:500}
    article,aside{background:#ffffff0d;border:1px solid #ffffff20}
    article+article{margin-top:4px}
    b{color:var(--color);width:70px;font-size:10.5px;letter-spacing:.4px}
    section{height:70px;background:#fbfcfb;color:#112834;padding:0 14px;border-left:5px solid var(--color)}
    section+section{margin-top:6px}
    strong{font-size:17px;line-height:25px;letter-spacing:-.25px}
    small{color:#394d59;font-size:14px}
    footer{border-top:1px solid #ffffff30;padding-top:18px;margin-top:20px;row-gap:8px}
    footer h2{margin-bottom:5px}
    aside{padding:9px 12px;border-left:4px solid var(--color);font-size:14px;line-height:20px;position:relative}
    aside strong{font-size:15px;color:var(--color);line-height:20px}
    aside::after{content:'\u27f6';color:var(--color);position:absolute;right:-80px;width:80px;text-align:center;font-size:30px}
    label{display:flex;align-items:center;justify-content:space-between;background:#edf8f4;color:#12322c;border-radius:10px;font-weight:600;padding:0 14px}
    em{font-style:normal;background:#16523e;color:white;padding:7px 12px;border-radius:7px;font-size:13px}
    @media(max-width:600px){
      main{padding:16px}
      header,footer{display:block}
      svg,aside::after{display:none}
      h2{margin-bottom:10px}
      article{font-size:13px;height:34px;padding:0 7px;gap:4px;border-left:4px solid var(--color)}
      b{width:62px;font-size:9px}
      header div+div,footer h2+h2{margin-top:16px}
      section{height:58px}
      aside{margin-top:10px;border-radius:9px 9px 0 0}
      label{padding:8px 12px;border-radius:0 0 9px 9px}
      footer h2{display:inline-flex;font-size:16px;gap:6px}
      footer h2+h2{margin:0 0 0 14px}
      footer h2{font-size:0;gap:0}
      footer h2::after{content:'Agents work';font-size:16px;margin-left:6px}
      footer h2+h2::after{content:'You approve'}
    }
  </style><main><header>
    <div>${heading(1,'Six messages arrive')}
    ${rows.map(([k,app,line])=>`<article style="--color:${colors[k]}"><b>${app}</b>${line}</article>`).join('')}</div>
    <div>${heading(2,'Taskuary triages them')}
    ${routes.map(([title,line],i)=>`<section style="--color:${colors[i]}"><strong>${title}</strong><small>${line}</small></section>`).join('')}</div>
  </header><svg viewBox="0 0 838 360">${curves.join('')}</svg>
  <footer>${heading(3,'Agents do the work')}${heading(4,'You review and approve')}
    ${routes.filter(r=>r[2]).map(([title,,work,action],i)=>`
      <aside style="--color:${colors[i]}"><strong>${title}</strong>${work}</aside>
      <label>${action}<em>Approve</em></label>`).join('')}
  </footer></main>`);
  for (const [width,name] of [[360,'triage-mobile'],[838,'triage']]) {
    await page.setViewport({width,height:600,deviceScaleFactor:2});
    const height = await page.evaluate(()=>document.querySelector('main').offsetHeight);
    await page.setViewport({width,height,deviceScaleFactor:2});
    await page.screenshot({path:`docs/readme/${name}.png`});
    await page.screenshot({path:`.codex-tmp/readme/preview-${name}.png`,clip:{x:0,y:0,width,height,scale:0.5}});
  }
  if (!process.argv.includes('--still')) await animate(page,rows,colors);
} finally {await browser.close();}

async function animate(page,rows,colors) {
  // Keep the full story legible on frame zero and when animation is disabled.
  const frames = '.codex-tmp/readme/triage-frames';
  await mkdir(frames, {recursive:true});
  const fps = 20, count = 180;
  await page.setViewport({width:838,height:page.viewport().height,deviceScaleFactor:1.25});
  await page.evaluate(({rows,colors}) => {
    const work = [...document.querySelectorAll('aside')];
    const approvals = [...document.querySelectorAll('label')];
    const messages = [...document.querySelectorAll('article')];
    const destinations = [...document.querySelectorAll('section')];
    const paths = [...document.querySelectorAll('path')];
    const signals = paths.map(path => {
      const dot = document.createElementNS('http://www.w3.org/2000/svg','circle');
      dot.setAttribute('fill','#fff');
      dot.setAttribute('stroke',path.getAttribute('stroke'));
      dot.setAttribute('stroke-width',3);
      path.parentNode.appendChild(dot);
      return dot;
    });
    const pulse = t => t < 0 || t > 1 ? 0 : Math.sin(Math.PI*t)**2;
    window.seek = t => {
      const hits = destinations.map(()=>0);
      rows.forEach(([k],i) => {
        const elapsed = t - .45 - i*.79;
        const glow = pulse(elapsed/1.22);
        const travel = Math.min(1,Math.max(0,(elapsed-.32)/.64));
        const point = paths[i].getPointAtLength(paths[i].getTotalLength()*travel);
        const color = colors[k];
        messages[i].style.background = color + Math.round(13+54*glow).toString(16).padStart(2,'0');
        messages[i].style.boxShadow = '0 0 0 '+glow*2+'px '+color;
        paths[i].style.strokeWidth = 2.5 + 1.8*glow;
        const dot = signals[i];
        dot.setAttribute('cx',point.x);
        dot.setAttribute('cy',point.y);
        dot.setAttribute('r',5.5);
        dot.style.opacity = Math.min(1,travel*6,(1-travel)*6);
        hits[k] = Math.max(hits[k],pulse((elapsed-.72)/1.25));
      });
      work.forEach((card,k)=>{
        const start = t - 5.3 - k*.83;
        card.style.boxShadow = '0 0 0 '+2*pulse(start/.95)+'px '+colors[k];
        approvals[k].style.boxShadow = '0 0 0 '+3*pulse((start-.4)/.95)+'px '+colors[k];
      });
      destinations.forEach((card,k)=>{
        const glow=hits[k];
        card.style.boxShadow='0 0 0 '+(3*glow)+'px '+colors[k]+',0 0 '+(25*glow)+'px '+colors[k]+'80';
        card.style.transform='translateX('+Math.round(5*glow)+'px)';
      });
    };
  },{rows,colors});
  for (let i=0;i<count;i++) {
    await page.evaluate(t=>window.seek(t),i/fps);
    await page.screenshot({path:frames+'/'+String(i).padStart(3,'0')+'.png'});
  }
  const ffmpeg = process.env.FFMPEG_PATH || execFileSync('python',['-c','import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'],{encoding:'utf8'}).trim();
  execFileSync(ffmpeg,['-y','-v','error','-framerate',String(fps),'-i',frames+'/%03d.png','-frames:v',String(count),
    '-c:v','libwebp_anim','-lossless','1','-compression_level','4','-loop','0','docs/readme/triage.webp']);
}
