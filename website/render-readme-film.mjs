// Run from the repository root. All UI images come from the fictional demo.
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
  const PI=Math.PI, TAU=2*PI, {sin,cos,pow}=Math;
  const ink='#151b26', blue='#2568bf';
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
  function text(s,x,y,size,color=ink,weight=600,alignment='center',max=1390){
    g.fillStyle=color;
    g.font=weight+' '+size+'px "Segoe UI",Arial,sans-serif';
    g.textBaseline='middle';g.textAlign=alignment;g.letterSpacing=(-.046*size)+'px';
    g.fillText(s,x,y,max);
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
  function stage(t){
    rect(0,0,1440,810,0,ramp(0,0,0,810,['#eff1f6','#fcfcfd','#ebedf1']));
    light(830,402,835,608,'#ffffffde');
    light(1210,157,678,472,'#b2dcff68');
    light(1120,740,717,434,'#d7c8ff4e');
    light(66,697,450,364,'#ffdac83a');
  }
  // A polished six-spoke inlay. Specular bands travel independently of the face.
  function mark(r,rot,col) {
    at(0,0,r/100,rot,1,()=>{
      g.fillStyle=col;g.strokeStyle=col;g.lineWidth=11;
      g.beginPath();g.arc(0,0,26,0,TAU);g.stroke();
      for(let i=0;i<6;i++){
        g.rotate(PI/3);
        rect(-5.5,26,11,55,1,col);
        g.beginPath();g.arc(0,81,17,0,TAU);g.fill();
      }
    });
  }
  function halo(x,y,w,h,color,thick=1){
    g.beginPath();g.ellipse(x,y,w,h,0,0,TAU);g.strokeStyle=color;g.lineWidth=thick;g.stroke();
  }
  function rim(w,h,r,offset){
    const band=ramp(-w*.52,-h*.3,w*.5,h*.3,['#e6e9ef','#7e8a9b','#fbfdff','#afb9c6','#777f94','#f8faff','#b2bed0','#fcfeff','#a4adba']);
    rect(-w/2,-h/2+offset,w,h,r,band);
    rect(-w/2,-h/2,w,h,r,ramp(-w*.52,0,w*.48,h*.18,['#ffffff','#c6d1df','#fff','#848da0','#fafcff','#ced5e3']));
    rect(2-w/2,2-h/2,w-4,h-4,r-2,'#fdfefe');
  }
  function icon(time,roll=0){
    const sweep=.5+.5*sin(time*1.46);
    light(15,126,185,66,'#0c264e5b');
    light(0,116,133,36,'#10204a4d');
    rim(246,246,62,10);
    rect(-119,-119,238,238,58,ramp(-110,-122,110,124,['#89b1d5','#364e70','#0c1c37','#253e5b','#8dabc5']));
    rect(-116,-116,232,232,56,ramp(-105,-107,88,127,['#506e92','#324e73','#192e50','#0a1b35']));
    g.save();shape(-115,-115,230,230,55);g.clip();
    light(-50+117*sweep,-111,177,138,'#98cdffaf');
    light(97,124,125,110,'#437dca9f');
    g.beginPath();g.moveTo(-135,-106);g.lineTo(130,-145);g.lineTo(130,-76+30*sweep);
    g.bezierCurveTo(86,-106,18,-12,-127,6+18*sweep);
    g.fillStyle=ramp(0,-120,0,30,['#ffffff25','#ffffff06']);g.fill();
    at(0,3,1,0,1,()=>mark(85,roll,'#020f3177'));
    mark(85,roll,ramp(-57,-65,63,70,['#f9fdff','#d8e9ff','#fff','#f9fbff','#d7e6ff']));
    const x=-425+850*sweep;
    rect(-120,-120,240,240,0,ramp(x-60,0,x+61,46,['#ffffff00','#ffffff18','#ffffff00']));
    g.restore();
  }
  const apps=['outlook','gmail','teams','whatsapp','slack','github'];
  function app(key,x,y,w) {
    g.drawImage(pictures[key],x-w/2,y-w/2,w,w);
  }
  function tile(key,time){
    light(4,68,117,51,'#2b406336');
    light(2,62,76,22,'#425b7628');
    rim(126,126,34,5);
    rect(-60,-60,120,120,32,ramp(-62,-70,61,76,['#fff','#fefeff','#e9edf4']));
    app(key,0,-2,88);
  }
  function caption(s,x,y,size,k,color=ink,align='center'){
    at(x,y+26*(1-k),1,0,k,()=>text(s,0,0,size,color,600,align));
  }
  // All entrances are sampled on the same clock. The last half-second is the first pose.
  function opening(t,withIcon=true){
    const inwards=fade(t-1.85,1.36), reveal=fade(t-2.64,.95);
    const phi=.12*sin(t*1.25)-inwards*.72;
    const mx=mix(720,212,reveal),my=mix(351,166,reveal);
    const pulse=1+.022*sin(t*2);
    at(710,371,1,0,1-reveal,()=>light(0,0,656,317,'#afcfff64'));
    at(720,351,1-inwards*.85,phi,1-inwards,()=>{
      for(let j=0;j<5;j++){
        const w=469+j*24,h=197+j*15;
        halo(0,0,w,h,'#8caed02e',1.35);
        halo(0,-2,w,h,'#ffffffbc',2);
        const a=t*1.05+j*2.31;
        g.beginPath();g.ellipse(0,0,w,h,0,a,a+.39);
        g.strokeStyle=ramp(w*cos(a),h*sin(a),w*cos(a+.39),h*sin(a+.39),['#689dd200','#5080b4a8']);g.lineWidth=2;g.stroke();
        light(w*cos(a+.39),h*sin(a+.39),13,13,'#648bd4b8');
      }
    });
    const cards=apps.map((key,i)=>{
      const a=TAU*i/6+phi;
      const depth=sin(a);
      return {key,depth,a,i};
    });
    for(const {key,depth,a,i} of cards){
      const k=fade(t-1.97-i*.075,.91);
      const x=mx+510*cos(a+.37*k)*(1-k);
      const y=my+(242*depth+6*sin(t*2.3+i))*(1-k);
      at(x,y,(1+depth*.14)*(1-k),.067*sin(a*2+.3+t)-k*.14,1-k,()=>tile(key,t));
    }
    if(withIcon)at(mx,my,mix(pulse+.1*inwards,.32,reveal),-.04*sin(t*1.47),1,()=>icon(t,inwards*PI/3));
    caption('Six inboxes. One place.',720,714,69,1-fade(t-1.68,.56));
  }
  const messages=[
    ['teams','Can we see vendor spend?'],
    ['gmail','Include the top vendors.'],
    ['whatsapp','Every week would be great.']
  ];
  function requests(t){
    const merge=fade(t-5.54,1.29);
    const appear=fade(t-3.26,.71);
    
    const hx=mix(212,397,merge),hy=mix(166,413,merge);
    if(t>=3.59) at(hx,hy,.32+.04*merge,0,1-fade(t-5.98,.4),()=>icon(t));
    at(269,162,1,0,appear*(1-fade(t-5.3,.35)),()=>text('Taskuary',0,0,39,ink,600,'left'));
    for(let i=0;i<3;i++){
      const q=ease(t-3.22-i*.45,.86);
      const y=310+i*152;
      const k=fade(t-5.33-.092*i,.93);
      at(mix(1120-120*q+32*sin(t+i),720,k),mix(y,418,k)+(1-q)*84,1-k*.46,0,q*(1-fade(k,1)),()=>{
        const w=666;
        light(0,55,413,70,'#36476e24');
        light(0,57,318,20,'#3f59731a');
        rect(-w/2,-60,w,123,34,'#d3dae6');
        rect(-w/2,-62,w,123,34,ramp(0,-62,0,61,['#ffffff','#f9fbff']));
        app(messages[i][0],-270,0,66);
        text(messages[i][1],-212,-4,35,ink,500,'left',521);
      });
    }
    const a=fade(t-3.54,.81)*(1-fade(t-5.44,.64));
    caption('Three',164,382,99,a,ink,'left');
    caption('messages.',164,477,99,a,blue,'left');
    const form=fade(t-5.97,.43)*(1-fade(t-7.17,.42));
    at(720,415+30*(1-form),.89+form*.11,0,form,()=>{
      light(0,61,547,116,'#0b33593b');
      rect(-412,-95,824,195,47,'#c7d3e0');
      rect(-412,-98,824,195,47,paper);
      at(-323,-2,.41,0,1,()=>icon(t));
      text('Vendor spend, weekly',-232,-25,47,ink,600,'left');
      text('3 messages',-230,35,29,'#687383',400,'left');
      at(319,-1,1,0,1,()=>{
        halo(0,0,24,24,'#c9d7ea',5);
        g.beginPath();g.arc(0,0,24,t*5,t*5+3.7);g.strokeStyle=blue;g.lineWidth=5;g.lineCap='round';g.stroke();
      });
    });
    caption('One task.',720,204,92,fade(t-5.84,.61)*(1-fade(t-6.94,.42)));
  }
  const paper='#fff';
  function report(t){
    const open=fade(t-6.8,1.29), focus=fade(t-9.45,1.63), zoom=fade(t-12.32,1.05);
    const cardX=mix(720,485,focus)+zoom*235, cardY=mix(426,458,open)-focus*15-zoom*42;
    const fac=.76+.41*open-.17*focus;
    const w=mix(816,863,open),h=mix(185,531,open);
    const alpha=fade(t-7.11,.36)*(1-fade(t-12.86,.4));
    at(cardX,cardY,fac*(1-zoom*.79),0,alpha,()=>{
      light(0,h/2,626,105,'#233d6336');
      light(0,h/2,422,45,'#3452782c');
      rim(w,h,32,6);
      g.save();shape(-w/2+8,-h/2+8,w-16,h-16,24);g.clip();
      rect(-442,-265,900,560,0,'#fff');
      g.globalAlpha*=fade(t-7.4,.54);
      const screen=pictures.dash;
      // Show the app's original two comparison panels and lift its bars in one wave.
      const src=(x,y,w,h,X,Y,W,H)=>g.drawImage(screen,x*2,y*2,w*2,h*2,X,Y,W,H);
      src(445,236,829,314,-414,-248,829,314);
      for(let j=0;j<100;j++){
        const b=fade(t-7.34-.008*j,.72);
        const width=8.29;
        if(b>0)src(445+j*width,550,width,147,-414+j*width,213-147*b,width+.25,b*147+.5);
      }
      src(445,697,829,35,-414,213,829,35);
      const glint=-850+1900*fade(t-7.1,1.71);
      rect(-430,-275,860,550,0,ramp(glint-140,-50,glint+140,65,['#ffffff00','#ffffff64','#ffffff00']));
      g.restore();
    });
    caption('Your agent builds the dashboard.',720,87,53,fade(t-7.5,.63)*(1-focus));
    at(1192-28*focus,400,1,0,focus*(1-fade(t-12.12,.47)),()=>{
      text('This week',0,-104,42,'#505e73',500);
      text('+3.5%',0,0,126,'#147650');
      text('vs. last week',0,105,32,'#546070',400);
    });
  }
  function end(t){
    const k=fade(t-12.97,.83),reset=fade(t-16.26,1.74);
    if(t<13.98)at(720,405,.36+.64*k,0,k,()=>icon(t,k*PI/3));
    else{
      const r=fade(t-13.98,.8)*(1-fade(t-16.37,1.05));
      const x=mix(720,398,r);
      const y=mix(405,351,reset)-40*r;
      at(x,y,1-.16*r,0,1,()=>icon(t+fade(t-16.95,1.05)*(4*TAU/1.46-18)));
      at(552+42*(1-r),360,1,0,fade(t-14.48,.45)*(1-fade(t-16.1,.46)),()=>{
        text('Taskuary',0,0,132,ink,600,'left');
      });
      caption('Your inbox, already at work.',720,565,47,fade(t-14.66,.65)*(1-fade(t-16.23,.62)),'#44526b');
    }
    if(reset>0)at(720,405,.84+.16*reset,0,fade(t-16.93,1.07),()=>{
      g.translate(-720,-405);opening(t-18,false);
    });
  }
  window.frame=(t,small=false)=>{
    g.setTransform(4/3,0,0,4/3,0,0);g.globalAlpha=1;
    stage(t);
    if(t<3.59)opening(t);
    if(t>3.2&&t<8.15)requests(t);
    if(t>=6.8&&t<13.95)report(t);
    if(t>12.85)end(t);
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
  const tones=[293.665,440,554.365,659.255,880];
  for(const [at,freq] of [[.05,146.832],[3.22,123.47],[6.28,98],[7.8,146.832],[10.32,110],[13.34,146.832]]){
    key(at,freq,.152,3.94);
    key(at+.012,1.498*freq,.084,3.92,.13);
  }
  for(const [i,t] of [.1,.49,.92,1.32,1.86,2.35].entries())key(t,tones[[0,1,2,4,3,1][i]],.086,1.63,i*.1-.25);
  for(const [i,t] of [3.45,3.9,4.35].entries()){
    key(t,tones[i+1],.12,1.18,.17);
    key(t,1100,.16,.085,.2);
  }
  for(const [i,t] of [5.85,6.12,6.45,7.46,7.86,8.22,8.64,9.34,10.62,11.2,11.54,12.32,13.48,13.65,13.84,14.04].entries()){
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
    const images=Object.fromEntries(['post','code','dash'].map(k=>[k,'data:image/png;base64,'+readFileSync('.codex-tmp/readme/retina-'+k+'.png').toString('base64')]));
    const logos=readFileSync('website/src/logos.jsx','utf8');
    for(const key of ['outlook','teams','slack','whatsapp','gmail','github']){
      const shapes=logos.split('  '+key+': (p) => (')[1].split('<S {...p}>')[1].split('</S>')[0]
        .replace(/\{\/\*[\s\S]*?\*\/\}/g,'').replaceAll('strokeWidth','stroke-width')
        .replace(/style=\{\{ fill: "var\([^,]+, (#[a-f0-9]+)\)" \}\}/gi,'fill="$1"');
      images[key]='data:image/svg+xml;base64,'+Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="384" height="384" viewBox="0 0 24 24">'+shapes+'</svg>').toString('base64');
    }
    await page.evaluate(studio,{images});
    for(const t of [0,1.8,2.68,3.47,4.9,5.94,6.75,7.38,8.9,11.7,13.38,14.32,15.9,17.18]){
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
