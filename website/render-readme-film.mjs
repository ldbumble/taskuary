// Run from the repository root. Animated reconstruction of the fictional TQ-0001 task.
// Pass --proof for a stills review, --encode to reuse a previously rendered video.
import { launch } from './browser.mjs';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { spawn, execFileSync } from 'node:child_process';
import { once } from 'node:events';

const out = '.codex-tmp/readme/film';
mkdirSync(out, {recursive:true});
const fps=30, duration=18;
const proof=process.argv.includes('--proof');
const ffmpeg=process.env.FFMPEG_PATH || execFileSync('python',['-c','import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'],{encoding:'utf8'}).trim();

async function studio({images}) {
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
  const ink='#151b26';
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
  function light(x,y,w,h,col) {
    g.save();g.translate(x,y);g.scale(w,h);
    const rad=g.createRadialGradient(0,0,0,0,0,1);
    rad.addColorStop(0,col);rad.addColorStop(.46,col.slice(0,7)+Math.round(parseInt(col.slice(7),16)*.42).toString(16).padStart(2,'0'));rad.addColorStop(1,col.slice(0,7)+'00');
    g.fillStyle=rad;g.fillRect(-1,-1,2,2);g.restore();
  }
  const slate='#50687c', green='#236549', muted='#606e78', hair='#dce2e3', paper='#fffefc';
  const money=n=>'$'+Math.round(n).toLocaleString('en-US');
  const spring=t=>1-Math.exp(-8*clamp(t))*Math.cos(5*clamp(t));
  function label(s,x,y,size=23,col=ink,w=500,align='left'){
    g.font=w+' '+size+'px "Segoe UI",Arial,sans-serif';
    g.textBaseline='middle';g.textAlign=align;g.letterSpacing=(-.022*size)+'px';
    g.fillStyle=col;g.fillText(s,x,y);
  }
  function line(x,y,X,Y,col=hair,width=1.5){
    g.beginPath();g.moveTo(x,y);g.lineTo(X,Y);g.strokeStyle=col;g.lineWidth=width;g.stroke();
  }
  function panel(x,y,w,h,r=22,col=paper,depth=1){
    g.save();g.shadowColor='#10293930';g.shadowBlur=45*depth;g.shadowOffsetY=17*depth;
    rect(x,y,w,h,r,col);g.restore();
    shape(x,y,w,h,r);g.lineWidth=1.6;g.strokeStyle='#40556727';g.stroke();
  }
  function check(x,y,k=1){
    at(x,y,k,0,1,()=>{
      rect(-16,-16,32,32,16,green);
      line(-7,0,-2,5,'white',3);line(-2,5,8,-6,'white',3);
    });
  }
  function env(x,y,w,col=slate){
    at(x,y,w/32,0,1,()=>{
      shape(-16,-11,32,22,4);g.strokeStyle=col;g.lineWidth=2.5;g.stroke();
      line(-14,-8,0,2,col,2.5);line(0,2,14,-8,col,2.5);
    });
  }
  function pointer(t,a,b,x,y){
    const k=fade(t-a,.62),press=fade(t-b+.12,.12)-fade(t-b,.18);
    const ring=clamp((t-b)/.48);
    at(x+(1-k)*236,y+(1-k)*146-50*sin(k*PI),1-.17*press,-.15,
      fade(t-a,.16)-fade(t-b-.27,.28),()=>{
        if(ring>0){shape(-55*ring,-55*ring,110*ring,110*ring,55*ring);g.strokeStyle='#ffffffaa';g.lineWidth=3*(1-ring);g.stroke()}
        const path=new Path2D('M0 0 L4 43 L15 33 L24 52 L34 47 L24 29 L40 28 Z');
        g.shadowColor='#0006';g.shadowBlur=6;g.strokeStyle='#fff';g.lineWidth=5;g.stroke(path);g.fillStyle='#162332';g.fill(path);
      });
  }
  function background(){
    rect(0,0,1440,810,0,ramp(0,0,1360,810,['#183347','#364e64','#142d3c']));
    light(100,170,900,660,'#63b2a377');
    light(1290,720,840,600,'#8d9edf55');
    g.strokeStyle='#dbf5ff20';g.lineWidth=1.4;
    for(let i=0;i<23;i++){
      g.beginPath();g.moveTo(-50,132+i*28);
      g.bezierCurveTo(430,830+i*18,900,-340+i*27,1490,40+i*30);g.stroke();
    }
  }
  function workspace(t){
    panel(60,50,1320,710,26,'#fbfaf7',1.35);
    g.drawImage(pictures.icon,90,72,46,46);label('Taskuary',149,96,31,ink,700);
    rect(328,71,104,48,24,slate);label('Chat',380,95,23,'white',600,'center');
    label('Board',459,95,23,muted);label('Game',558,95,23,muted);
    label('Sample inbox',1342,95,22,muted,500,'right');
    line(60,140,1380,140);line(445,140,445,760);
    label('Tasks',94,188,27,ink,650);
    const opened=fade(t-2.42,.7);
    const tasks=[['Marcus Reed','Month-end close'],['Sasha Lee','New starter on Monday'],['BrightPath IT','Invoice 88213'],['Paula Vance','Thursday’s call']];
    tasks.forEach(([name,msg],i)=>{
      const y=234+i*116-(i ? (1-opened)*110 : 0);
      if(i===0&&opened===0)return;
      at(84,y,1,0,i?1:fade(t-2.85,.24),()=>{
        if(!i)rect(0,0,338,102,15,'#e0ebee');
        env(33,34,26);label(name,60,34,23,ink,620);label(msg,60,68,22,muted);
      });
    });
    label('TQ-0001',482,191,22,slate,600);
    label('Month-end close',602,190,29,ink,650);
    line(445,233,1380,233);
    const k=fade(t-2.6,.58);
    at(909,354,1,0,k,()=>{
      panel(-370,-82,788,152,16,'#fff',.14);
      label('Marcus Reed',-340,-40,25,ink,650);
      label('Can you find the $4,180 difference before Thursday?',-340,14,28);
    });
    at(902,531,1,0,fade(t-2.82,.36),()=>{
      g.drawImage(pictures.icon,-404,-32,44,44);
      label('Agent',-346,-11,25,slate,650);
      label('Comparing the bank feed with the August export…',-400,48,30);
      rect(-400,100,776,9,5,'#dfe5e7');
      rect(-400,100,776*fade(t-2.94,1.88),9,5,slate);
    });
  }
  function incoming(t){
    const k=fade(t-2.36,.78), small=fade(t-2.35,.72);
    at(mix(720,250,k),mix(405,287,k),mix(1+.025*fade(t,2.4),.31,small),-.025*sin(k*PI),1-fade(t-2.88,.22),()=>{
      panel(-510,-190,1020,380,32,paper,1.6);
      g.drawImage(pictures.outlook,-454,-138,64,64);
      label('Marcus Reed',-370,-107,32,ink,650);
      label('Inbox   /   Just now',452,-107,24,muted,500,'right');
      line(-450,-47,450,-47);
      label('We’re short by $4,180.',-451,19,65,ink,680);
      rect(-12,61,190*ease(t-.25,.68),6,3,'#dd9760');
      label('Can you find the difference before Thursday?',-450,117,38,slate);
    });
  }

  // Four illustrative line items for the sample inbox's $4,180 discrepancy.
  const transfers=[1250,980,1450,500];
  function audit(t){
    const enter=spring((t-4.34)/1.14),leave=fade(t-10.04,.88);
    at(720+1260*(1-enter)-1420*leave,405,1+.022*fade(t-6,4),.025*(1-enter),fade(t-4.34,.13),()=>{
      panel(-574,-322,1148,644,26,paper,1.4);
      g.drawImage(pictures.icon,-526,-277,50,50);
      label('August reconciliation',-454,-251,40,ink,680);
      const done=fade(t-7.65,.34);
      rect(242,-281,280,60,30,done?'#e0f1e7':'#e8edf2');
      label(done?'4 transfers found':'Checking 1,284 rows',382,-252,25,done?green:slate,620,'center');
      line(-574,-187,574,-187);
      label('Bank feed',-516,-144,26,muted,600);
      label('Amount',122,-144,26,muted,600,'right');
      label('August export',273,-144,26,muted,600);
      let total=0;
      transfers.forEach((amount,i)=>{
        const y=-69+i*76, start=5.06+i*.56, k=spring((t-start)/.85);
        total+=amount*fade(t-start-.1,.44);
        at(-110*(1-k),y,1,0,fade(t-start,.32),()=>{
          rect(-534,-33,1070,66,12,i%2?'#f5f6f5':'#edf3f6');
          label('Aug '+['04','12','19','28'][i],-510,0,25,slate,600);
          label('Internal transfer',-355,0,28);
          label(money(amount),122,0,30,ink,650,'right');
          const reveal=fade(t-start-.16,.35);
          line(156,0,156+87*reveal,0,'#d79d68',3);
          at(273+44*(1-reveal),0,1,0,reveal,()=>{
            label('Missing',0,0,27,'#995421',600);
          });
        });
      });
      const solved=fade(t-7.38,.53);
      rect(-534,214,1070,82,15,solved?'#deefe5':'#eaeff3');
      label('Unexplained difference',-504,254,29,solved?green:slate,600);
      check(406,254,solved);
      label(money(4180-total),504,254,42,solved?green:ink,700,'right');
    });
  }
  function reply(t){
    const open=spring((t-10.22)/1.16),sent=fade(t-15.31,.36);
    at(720+(1-open)*1360,405,1+.02*fade(t-11,4),0,fade(t-10.22,.12),()=>{
      panel(-529,-303,1058,606,26,paper,1.3);
      g.drawImage(pictures.icon,-480,-262,48,48);
      label(sent?'Reply sent':'Review reply',-412,-238,36,ink,660);
      label('Simulated email',475,-238,23,muted,500,'right');
      line(-529,-177,529,-177);
      env(-457,-124,34);label('To   Marcus Reed',-417,-124,28,slate,600);
      label('Re: Month-end close',-474,-55,42,ink,670);
      ['Marcus, the bank shows four internal transfers','that the August export left out. They add up to','exactly $4,180. That explains the full gap.'].forEach((s,i)=>{
        const k=ease(t-10.74-.17*i,.62);
        at(-474,24+53*i+25*(1-k),1,0,k,()=>label(s,0,0,37,ink,470));
      });
      line(-529,184,529,184);
      at(-475,240,1,0,1-sent,()=>label('Edit draft',0,0,27,slate,600));
      at(351,242,1-.06*(fade(t-15.18,.13)-fade(t-15.31,.19)),0,1,()=>{
        rect(-123,-39,246,78,16,sent?green:slate);
        label(sent?'✓   Sent':'Send now',0,0,31,'#fff',620,'center');
      });
      pointer(t,14.48,15.31,383,252);
    });
  }
  window.frame=(t,small=false)=>{
    g.setTransform(4/3,0,0,4/3,0,0);g.globalAlpha=1;g.lineCap='round';g.lineJoin='round';
    background();
    const inbox=fade(t-2.27,.76), focus=fade(t-4.31,.62),reset=fade(t-17.06,.9);
    at(720,405,.92+(.08*inbox-.1*focus)*(1-reset),0,.24+(.76*inbox-.77*focus)*(1-reset),()=>{
      g.translate(-720,-405);workspace(t);
    });
    if(t<3.14)incoming(t);
    if(t>4.34&&t<10.92)audit(t);
    if(t>10.22){
      at(720,405-920*reset,1-.14*reset,.055*reset,1-fade(reset-.65,.35),()=>{
        g.translate(-720,-405);reply(t);
      });
    }
    if(t>17.06)at(720,405+700*(1-reset),.9+.1*reset,0,fade(reset,.36),()=>{
      g.translate(-720,-405);incoming(0);
    });

    // A paper plane follows the click, clearing the draft before the loop resets.
    if(t>15.34&&t<16.74){
      const k=clamp((t-15.34)/1.4);
      const pos=u=>[1050+525*u-90*sin(PI*u),640-571*u+30*sin(2*PI*u)];
      for(let j=1;j<=32;j++){
        const u=k-j*.008;
        if(u<0)break;
        line(...pos(u),...pos(u+.008),'rgba(71,148,126,'+(.8*(1-j/32))+')',4*(1-j/33));
      }
      const [x,y]=pos(k);
      at(x,y,spring(k*4),-.62+.69*k,1,()=>{
        g.shadowColor='#16354748';g.shadowBlur=14;g.shadowOffsetY=7;
        g.fillStyle='#438b7a';g.fill(new Path2D('M-49 -6 L46 -34 L-8 41 L-17 8 Z'));
        g.shadowColor='transparent';g.fillStyle='#a6dfcc';
        g.fill(new Path2D('M-49 -6 L46 -34 L-17 8 Z'));
        g.fillStyle='#205953';g.fill(new Path2D('M-17 8 L46 -34 L-12 15 L-19 32 Z'));
      });
    }
    if(small){
      const preview=document.createElement('canvas');preview.width=768;preview.height=432;
      preview.getContext('2d').drawImage(c,0,0,768,432);
      return preview.toDataURL('image/jpeg',.96).split(',')[1];
    }
    return c.toDataURL('image/jpeg',.966).split(',')[1];
  };
}

// Render resonant keys, soft mechanical clicks and a stereo bed. No external music.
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
  for(const start of [2.33,4.23,10.08,15.37,17.02]){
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
  for(const [at,freq] of [[.05,146.832],[2.55,123.47],[4.44,98],[7.48,146.832],[10.32,110],[15.31,146.832]]){
    key(at,freq,.152,3.94);
    key(at+.012,1.498*freq,.084,3.92,.13);
  }
  for(const [i,t] of [.1,.49,.92,1.32,1.86,2.35].entries())key(t,tones[[0,1,2,4,3,1][i]],.086,1.63,i*.1-.25);
  for(const [i,t] of [5.21,5.77,6.33,6.89].entries()){
    key(t,tones[i+1],.12,1.18,.17);
    key(t,1100,.16,.085,.2);
  }
  for(const [i,t] of [2.54,2.84,3.08,4.48,7.51,7.69,7.88,9.34,10.46,10.81,11.1,12.32,14.62,15.31,15.47,15.69].entries()){
    key(t,tones[[3,2,1,0,1,2,3,4,2,1,2,1,0,1,2,4][i]],.098,2.52,.15*Math.sin(i));
  }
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
    const logos=readFileSync('website/src/logos.jsx','utf8');
    for(const key of ['outlook']){
      const shapes=logos.split('  '+key+': (p) => (')[1].split('<S {...p}>')[1].split('</S>')[0]
        .replace(/\{\/\*[\s\S]*?\*\/\}/g,'').replaceAll('strokeWidth','stroke-width')
        .replace(/style=\{\{ fill: "var\([^,]+, (#[a-f0-9]+)\)" \}\}/gi,'fill="$1"');
      images[key]='data:image/svg+xml;base64,'+Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="384" height="384" viewBox="0 0 24 24">'+shapes+'</svg>').toString('base64');
    }
    await page.evaluate(studio,{images});
    for(const t of [0,1.8,2.68,3.47,4.56,5.94,6.75,7.38,8.9,10.46,11.7,14.94,15.9,16.3,17.5]){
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
