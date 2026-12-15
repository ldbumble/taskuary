// Six fictional arrivals from taskuary/demo.py, condensed for the README.
import { launch } from './browser.mjs';
import { mkdir } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';

const browser = await launch();
try {
  const page = await browser.newPage();
  await mkdir('.codex-tmp/readme', {recursive:true});
  await page.setViewport({width: 980, height: 506, deviceScaleFactor: 2});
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
    ['ONE TASK','Year-end audit','Three requests together, due on the 15th.'],
    ['AGENT WORK','Reconcile the accounts','Four transfers explain the difference.'],
    ['YOUR REVIEW','Reply to Sam','Read the draft before you send it.'],
    ['FYI','Issue resolved','No new task.'],
  ];
  const curves = rows.map(([k],i)=>{
    const y=104+66*i, end=128+99*k;
    return '<path d="M451 '+y+' C510 '+y+' 490 '+end+' 549 '+end+'" fill="none" stroke="'+colors[k]+'" stroke-width="2.5"/><circle cx="451" cy="'+y+'" r="4.5" fill="'+colors[k]+'"/><circle cx="549" cy="'+end+'" r="4.5" fill="'+colors[k]+'"/>';
  });
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}
    body{margin:0;background:radial-gradient(ellipse at 85% 30%,#163d40,transparent 65%),#111f30;color:white;font:18px "Segoe UI",sans-serif}
    main{width:980px;height:506px;position:relative;background-image:radial-gradient(#a5d4de1a .7px, transparent 1px);background-size:16px 16px}
    svg{position:absolute;inset:0}
    h2{margin:0;position:absolute;top:27px;font-size:22px;font-weight:600;letter-spacing:-.35px}
    article,section{position:absolute;border-radius:11px}
    article{left:32px;width:419px;height:54px;background:#ffffff0d;border:1px solid #ffffff20;display:flex;align-items:center;gap:12px;padding:0 14px;color:#f1f6fc;font-weight:500}
    b{font:bold 12px "Segoe UI";color:var(--color);letter-spacing:.65px}
    article b{width:83px;font-size:12px;letter-spacing:.25px}
    section{left:549px;width:399px;height:89px;display:flex;flex-direction:column;justify-content:center;background:#fbfcfb;color:#112834;padding:0 17px;border-left:5px solid var(--color)}
    section b{color:var(--ink);letter-spacing:1.5px}
    strong{font-size:21px;line-height:29px;letter-spacing:-.35px}
    small{color:#394d59;font-size:16px}
  </style><main><h2 style="left:32px">Six messages come in</h2><h2 style="left:549px">What happens in Taskuary</h2>
  <svg viewBox="0 0 980 506">${curves.join('')}</svg>
  ${rows.map(([k,app,line],i)=>`<article style="--color:${colors[k]};top:${77+66*i}px"><b>${app}</b>${line}</article>`).join('')}
  ${routes.map(([tag,title,line],i)=>`<section style="--color:${colors[i]};--ink:${['#275b9c','#12614b','#8f4b05','#5f5881'][i]};top:${83+99*i}px"><b>${tag}</b><strong>${title}</strong><small>${line}</small></section>`).join('')}</main>`);
  await page.screenshot({path:'docs/readme/triage.png'});
  await page.screenshot({path:'.codex-tmp/readme/preview-triage.png',clip:{x:0,y:0,width:980,height:506,scale:0.5}});
  // Keep the full story legible on frame zero and when animation is disabled.
  const frames = '.codex-tmp/readme/triage-frames';
  await mkdir(frames, {recursive:true});
  const fps = 20, count = 180;
  await page.setViewport({width:980,height:506,deviceScaleFactor:1.25});
  await page.evaluate(({rows,colors}) => {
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
        const elapsed = t - .45 - i*1.18;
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
} finally {await browser.close();}
