// Run from the repository root. Camera moves over the shipped bakery demo.
// Pass --proof for a stills review, --encode to reuse a previously rendered video.
import { launch } from './browser.mjs';
import { existsSync, readdirSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { spawn, execFileSync } from 'node:child_process';
import { once } from 'node:events';
const out = '.codex-tmp/readme/film';
mkdirSync(out, {recursive:true});
const fps=30, duration=18;
const proof=process.argv.includes('--proof');
const ffmpeg=process.env.FFMPEG_PATH || execFileSync('python',['-c','import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'],{encoding:'utf8'}).trim();
// Capture the shipped, offline demo. Only assets from site/demo can load.
async function capture(browser) {
  const p = await browser.newPage();
  await p.setViewport({width:1250,height:820,deviceScaleFactor:2});
  await p.setRequestInterception(true);
  p.on('request', req=>{
    const {origin,pathname}=new URL(req.url());
    const file=pathname==='/'?'/index.html':pathname;
    const type={html:'text/html',js:'text/javascript',css:'text/css',woff2:'font/woff2',png:'image/png',svg:'image/svg+xml',ico:'image/x-icon'}[file.split('.').pop()];
    const path='site/demo'+file;
    if(origin!=='http://localhost'||!type||!existsSync(path)) return req.abort();
    return req.respond({contentType:type,body:readFileSync(path)});
  });
  await p.goto('http://localhost/');
  await p.waitForSelector('.tq-pile-row .card');
  const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const snap=async name=>{
    await pause(700);
    await p.screenshot({path:out+'/'+name+'.png'});
  };
  await p.evaluate(()=>document.fonts.ready);
  await p.evaluate(()=>{
    const first=document.querySelector('.tq-pile-row');
    if(!first.innerText.includes('Bakery')) throw Error('Check demo task order before framing');
    first.querySelector('.card').click();
  });
  await p.waitForFunction(()=>document.body.innerText.includes('$540') &&
    [...document.querySelectorAll('button')].some(e=>e.innerText==='Send'));
  await pause(2600);
  const scroll=offset=>p.evaluate(offset=>{
    const v=document.querySelector('.tq-aui-viewport');
    v.scrollTop=v.scrollHeight-v.clientHeight-offset;
  },offset);
  await scroll(370);
  await snap('thread');
  await scroll(0);
  await snap('draft');
  await p.evaluate(()=>[...document.querySelectorAll('button')].find(e=>e.innerText==='Send').click());
  await p.waitForFunction(()=>document.body.innerText.includes('Sent'));
  await snap('sent');
  await p.close();
}
async function studio({images}) {
  const font=new FontFace('Space', 'url('+images.font+')');
  document.fonts.add(await font.load());
  delete images.font;
  const pictures = {};
  await Promise.all(Object.entries(images).map(async ([key,src])=>{
    const img = new Image();
    img.src=src;
    await img.decode();
    pictures[key]=img;
  }));
  const c=document.createElement('canvas');
  c.width=1920;c.height=1080;
  const g=c.getContext('2d',{alpha:false,willReadFrequently:true});
  const PI=Math.PI, {sin,pow}=Math;
  const clamp=x=>Math.max(0,Math.min(x,1));
  const fade=(x,d=1)=>{const k=clamp(x/d);return k*k*k*(10-15*k+6*k*k)};
  const mix=(a,b,q)=>a+(b-a)*q;
  const ease=(t,d=1)=>1-pow(1-clamp(t/d),4);
  function at(x,y,size,angle,opacity,fn) {
    if(size<.001||opacity<=0)return;
    g.save();g.translate(x,y);g.rotate(angle);g.scale(size,size);g.globalAlpha*=opacity;fn();g.restore();
  }
  function shape(x,y,w,h,r){
    g.beginPath();g.roundRect(x,y,w,h,r);
  }
  function rect(x,y,w,h,r,color){
    shape(x,y,w,h,r);g.fillStyle=color;g.fill();
  }
  function ramp(x,y,X,Y,colors){
    const gr=g.createLinearGradient(x,y,X,Y);
    colors.forEach((v,i)=>gr.addColorStop(i/(colors.length-1),v));
    return gr;
  }
  const dark='#102f2a', green='#057458';
  const smooth=(t,start,d=.65)=>fade(t-start,d);
  function label(str,x,y,size,color=dark,align='left'){
    g.fillStyle=color; g.font=size+'px Space'; g.textAlign=align;
    g.letterSpacing=(-size*.045)+'px';
    g.fillText(str,x,y);
  }
  function brand(x,y,s){
    at(x,y,s,0,1,()=>{
      g.drawImage(pictures.icon,0,-62,76,76);
      label('Taskuary',96,0,68);
    });
  }
  function panel(img,sx,sy,w,h,x,y,k){
    g.save();
    g.shadowColor='rgba(15,51,42,.19)'; g.shadowBlur=66; g.shadowOffsetY=30;
    rect(x,y,w*k,h*k,31,'white');
    g.restore();
    g.save(); shape(x,y,w*k,h*k,31);g.clip();
    g.drawImage(pictures[img],sx*2,sy*2,w*2,h*2,x,y,w*k,h*k);
    g.restore();
  }
  function pointer(x,y,t,click){
    const q=clamp((t-click)/.45);
    if(q>0){
      g.beginPath();g.arc(x,y,14+q*71,0,2*PI);
      g.strokeStyle='rgba(27,179,126,'+(1-q)+')';g.lineWidth=6;g.stroke();
    }
    at(x,y,1-.19*Math.exp(-((t-click)**2)/.006),-.13,1,()=>{
      g.shadowColor='#142e293d';g.shadowBlur=10;g.shadowOffsetY=6;
      const arrow=new Path2D('M0 0 L6 62 L21 46 L34 72 L47 65 L34 40 L56 39 Z');
      g.lineJoin='round';g.strokeStyle='white';g.lineWidth=8;g.stroke(arrow);g.fillStyle=dark;g.fill(arrow);
    });
  }
  window.frame=t=>{
    rect(0,0,1920,1080,0,ramp(0,0,1770,1120,['#faf9f3','#edf5ef','#c0e5d7']));
    const halo=g.createRadialGradient(1490,700,0,1490,700,880);
    halo.addColorStop(0,'#8ed5bb');halo.addColorStop(1,'#8ed5bb00');
    rect(0,0,1920,1080,0,halo);
    const wide=smooth(t,2.93,.84),mail=t>=17.48?0:smooth(t,4.75,.75);
    const chart=smooth(t,7.7,.72),draft=smooth(t,11.34,.74),end=smooth(t,16.2,.68);
    const reset=smooth(t,17.48,.52);
    if(t<3.8||reset){
      const a=t<4?1-wide:reset;
      at(-120*(1-a),0,1,0,a,()=>{
        brand(117,259,.81);
        label('Email, chats',110,483,128);
        label('and tickets.',110,614,128);
        label('One task list.',110,799,128,green);
      });
    }
    if(mail<1||reset){
      const a=reset?0:wide;
      const k=mix(2.32,1.18,a);
      const x=mix(1000-32*sin((reset?t-18:t)*PI/3),222,a)+ (reset?1000*(1-reset):0);
      const y=mix(93,56,a);
      at(0,0,1,0,reset||1,()=>{
        // Keep the actual email in view as the surrounding workspace falls away.
        const z=mix(k,2.75,mail);
        panel('thread',625*mail,246*mail,mix(1250,566,mail),mix(820,102,mail),
          mix(x,960-283*2.75,mail),mix(y,416,mail),z);
        const move=smooth(t,1.76,.94);
        at(0,0,1,0,smooth(t,1.68,.3)*(1-a)*(1-reset),()=>{
          pointer(x+k*mix(312,181,move),y+k*mix(394,239,move)-55*sin(PI*move),t,2.83);
        });
      });
    }
    if(mail===1&&chart<1){
      at(0,110*(1-mail)-130*chart,1,0,mail*clamp(1-2*chart),()=>{
        at(0,30*(1-smooth(t,5.5,.34)),1,0,smooth(t,5.5,.34),()=>{
          label('Your supplier raises butter prices by 9%.',960,278,80,dark,'center');
        });
        const k=2.75+.06*smooth(t,5.5,2.2);
        panel('thread',625,246,566,102,960-283*k,416,k);
      });
    }
    if(chart&&draft<1){
      at(0,140*(1-chart)-140*draft,1,0,clamp(2*chart-1)*clamp(1-2*draft),()=>{
        panel('thread',439,367,534,341,80,177,2.12);
        label('Your AI agent',1300,354,72);
        label('does the math.',1300,436,72);
        const total=Math.round(540*ease(t-8.35,.86));
        label('+$'+total,1285,652,172,green);
        label('over the winter',1301,742,59);
      });
    }
    if(draft&&end<1){
      at(0,140*(1-draft)-90*end,1,0,clamp(2*draft-1)*(1-end),()=>{
        const zoom=smooth(t,14.56,.6);
        const k=2.24+zoom*.12;
        const x=74-zoom*36,y=168-zoom*20;
        panel(t<15.25?'draft':'sent',442,355,528,328,x,y,k);
        label('AI drafts',1344,391,91);
        label('the reply.',1344,493,91);
        label('You decide',1344,665,91,green);
        label('when to send.',1344,760,78,green);
        const move=smooth(t,14.05,1);
        at(0,0,1,0,smooth(t,13.9,.32)*(1-smooth(t,15.28,.3)),()=>{
          pointer(x+k*mix(287,447,move),y+k*mix(215,293,move)-46*sin(move*PI),t,15.21);
        });
      });
    }
    if(end){
      at(0,75*(1-end)-90*reset,1,0,end*(1-reset),()=>{
        brand(602,577,2);
      });
    }
    return c.toDataURL('image/jpeg',.96).split(',')[1];
  };
}
function sound(){
  const rate=48000;
  const track=new Float32Array(rate*duration*2);
  function key(start,freq,level,decay,pan=0){
    for(let i=0;i<rate*decay;i++){
      const t=i/rate,idx=(i+Math.round(start*rate))*2;
      if(idx>=track.length)break;
      const angle=2*Math.PI*freq*t;
      const env=(1-Math.exp(-110*t))*Math.exp(-5*t/decay)*Math.min(1,(decay-t)*12);
      const y=env*level*(Math.sin(angle)+.26*Math.sin(2.002*angle)*Math.exp(-3*t)+.1*Math.sin(3.006*angle)*Math.exp(-6*t));
      track[idx]+=y*(1-pan);track[idx+1]+=y*(1+pan);
    }
  }
  // Soft filtered air underneath the card movements, with deterministic stereo pans.
  let seed=42;
  for(const start of [3,4.81,7.76,11.4,16.21]){
    let v=0;
    for(let i=0;i<rate*.62;i++){
      const u=i/(rate*.62), j=2*(Math.round(start*rate)+i);
      seed=(Math.imul(1664525,seed)+1013904223)>>>0;
      v+=.11*(seed/2147483648-1-v);
      const swish=v*.13*Math.sin(Math.PI*u)**3;
      track[j]+=swish*u;track[j+1]+=swish*(1-u);
    }
  }
  const tones=[293.665,440,554.365,659.255,880];
  for(const [i,t] of [0,2.83,5.06,8,11.65,15.22,16.5].entries()){
    const bass=[146.83,123.47,98,110,123.47,110,146.83][i];
    key(t,bass,.15,3.9);
    key(t+.012,1.498*bass,.084,3.92,.13);
  }
  for(const [i,t] of [.05,.48,.93,1.82,2.83,3.24,3.7,5.1,5.54,6,8,8.4,8.62,8.85,9.1,10,11.7,12.14,12.58,13.46,14.33,15.22,15.44,16.55].entries()){
    key(t,tones[[0,1,2,4,3,2,1,0,1,3,1,0,1,2,4,3,2,1,0,2,1,3,4,0][i]],.099,2,.15*Math.sin(i));
  }
  for(const t of [2.83,15.21])key(t,1100,.17,.08);
  for(let n=0;n<track.length;n++){
    if(n>11940)track[n]+=track[n-11940]*.21;
    if(n>21242)track[n]+=track[n-21242]*.112;
    track[n]*=Math.min(1,(track.length-n)/76000);
  }
  writeFileSync(out+'/sound.f32',Buffer.from(track.buffer));
}
if(!process.argv.includes('--encode')){
  const browser=await launch();
  try {
    const page=await browser.newPage();
    const images={icon:'data:image/png;base64,'+readFileSync('site/icon.png').toString('base64')};
    if(!process.argv.includes('--reuse')) await capture(browser);
    for(const name of ['thread','draft','sent']){
      images[name]='data:image/png;base64,'+readFileSync(out+'/'+name+'.png').toString('base64');
    }
    const font=readdirSync('site/demo/assets').find(n=>n.startsWith('space-grotesk-latin-600-'));
    images.font='data:font/woff2;base64,'+readFileSync('site/demo/assets/'+font).toString('base64');
    await page.evaluate(studio,{images});
    for(const t of [0,2.84,4,6,9.5,13,15.1,15.9,17]){
      writeFileSync(out+'/frame-'+t+'.jpg',Buffer.from(await page.evaluate(t=>window.frame(t,true),t),'base64'));
    }
    if(!proof){
      sound();
      const encoder=spawn(ffmpeg,['-y','-v','error','-f','image2pipe','-framerate',String(fps),'-c:v','mjpeg','-i','pipe:0','-f','f32le','-ar','48000','-ac','2','-i',out+'/sound.f32','-c:v','libx264','-pix_fmt','yuv420p','-crf','16','-threads','4','-preset','veryfast','-movflags','+faststart','-c:a','aac','-b:a','128k',out+'/Taskuary.mp4'],{stdio:['pipe','ignore','inherit'],windowsHide:true});
      const ended=once(encoder,'close');
      for(let i=0;i<duration*fps;i++){
        const jpeg=await page.evaluate(t=>window.frame(t),i/fps);
        if(!encoder.stdin.write(Buffer.from(jpeg,'base64')))await once(encoder.stdin,'drain');
        if(i%90===0)console.log('frame',i);
      }
      encoder.stdin.end();
      if((await ended)[0])throw Error('Video encoding failed');
    }
  } finally {await browser.close()}
}
if(!proof){
  const input=['-y','-v','error','-i',out+'/Taskuary.mp4'];
  execFileSync(ffmpeg,[...input,'-c:v','libx264','-crf','20','-preset','fast','-threads','4','-movflags','+faststart','-c:a','copy','docs/readme/Taskuary.mp4'],{windowsHide:true});
  execFileSync(ffmpeg,[...input,'-vf','fps=15,scale=896:504:flags=lanczos','-an','-c:v','libwebp_anim','-quality','68','-compression_level','3','-loop','0','docs/readme/taskuary-in-motion.webp'],{windowsHide:true});
}
