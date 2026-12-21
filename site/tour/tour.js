import {studio} from './studio.js';
const $=s=>document.querySelector(s), canvas=$('canvas'),ctx=canvas.getContext('2d');
const beats=[
 [0,'The brief','Would you|ship it?', 'Two AI agents review a release plan. The checks have to finish in 20 minutes.'],
 [4.4,'Codex','Run every|test.', 'Codex adds a full round of checks before each release.'],
 [9.1,'Claude','The catch?|20 minutes.', 'Claude flags a limit set six weeks earlier. The new checks could take two hours.'],
 [14.1,'The revision','Eight lanes.|One run.', 'Codex runs eight groups in parallel. Claude verifies the split still covers every test.'],
 [19.5,'The result','Over by|5 min 33 sec.', 'The rehearsal fails. The release stays on hold.'],
 [23.2,'Your call','Two agents.|Your call.', 'In Taskuary’s Debate mode, a second AI challenges the plan. You decide what ships.']
];
const duration=28, manual=new URLSearchParams(location.search).has('render');
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
const nav=$('nav'),play=$('#play'),read=$('#read');
const clamp=x=>Math.min(1,Math.max(0,x));
const audio=$('audio'),sound=$('#sound');
let audible=false;
function startAudio(){
 audio.currentTime=at;
 audio.play().catch(()=>{audible=false;sound.textContent='Sound off';sound.setAttribute('aria-pressed','false')})
}
sound.onclick=()=>{
 audible=!audible;sound.textContent=audible?'Sound on':'Sound off';
 sound.setAttribute('aria-pressed',String(audible));
 if(!audible)audio.pause();
 else if(!playing)play.click();
 else startAudio()
};
const jump=t=>scrollTo(0,t/duration*(document.documentElement.scrollHeight-innerHeight));
let at=0,target=0,then=0,playing=false,current=-1,dirty=true;
function setPlay(on){
 if(playing!==on){
  if(on&&audible)startAudio();
  if(!on)audio.pause();
 }
 playing=on;play.textContent=on?'Ⅱ':at>=27.96?'↻':'▶';
 play.setAttribute('aria-label',on?'Pause tour':at>=27.96?'Replay tour':'Play tour')
}
function seek(t){setPlay(false);target=Math.max(0,Math.min(t,duration));jump(target);dirty=true}
const buttons=beats.map(([start,name],i)=>{
 const btn=document.createElement('button');btn.textContent=name;
 btn.onclick=()=>seek(start+(i===3?2.1:i?1.45:0));btn.setAttribute('aria-label','Go to '+name);
 nav.append(btn);return btn
});
let room;
try{room=studio();$('#error').hidden=true}
catch(err){$('#error').innerHTML='This tour needs WebGL.<br><a href="../demo/">Open the interactive inbox instead</a>';throw err}
function resize(){
 const scale=Math.min(devicePixelRatio,1920/innerWidth,1600/innerHeight);
 canvas.width=Math.round(innerWidth*scale);canvas.height=Math.round(innerHeight*scale);
 // Limit the WebGL buffer independently from the high-DPI text layer.
 const factor=manual?1:Math.min(1,Math.sqrt(1050000/(canvas.width*canvas.height)));
 room.resize(Math.round(canvas.width*factor),Math.round(canvas.height*factor));dirty=true
}
function render(t,film=false){
 const w=canvas.width,h=canvas.height,phone=w/h<1.12;
 const i=beats.findLastIndex(b=>b[0]<=t);
 const [start,name,title,copy]=beats[i];
 const end=beats[i+1]?.[0]??duration;
 if(i!==current){
   current=i;read.textContent=title.replace('|',' ')+' '+copy;
   buttons.forEach((el,j)=>el.setAttribute('aria-current',String(i===j)))
 }
 buttons.forEach((el,j)=>el.style.setProperty('--progress',100*(j<i?1:j>i?0:clamp((t-start)/(end-start)))+'%'));
 room.render(t);ctx.drawImage(room.canvas,0,0,w,h);
 const shade=ctx.createLinearGradient(0,0,phone?0:w,phone?h:0);
 shade.addColorStop(0,'rgba(8,14,24,.97)');shade.addColorStop(.327,'rgba(9,15,26,.9)');
 shade.addColorStop(phone?.56:.54,'rgba(8,14,24,0)');ctx.fillStyle=shade;ctx.fillRect(0,0,w,h);
 const footer=ctx.createLinearGradient(0,h*.7,0,h);
 footer.addColorStop(0,'#090f1900');footer.addColorStop(1,'#090e19ec');
 ctx.fillStyle=footer;ctx.fillRect(0,0,w,h);
 const u=phone?Math.min(w/420,h/765):Math.min(w/1440,h/750),x=w*.055;
 function text(s,x,y,font,color='#fff7e6'){
   ctx.fillStyle=color;ctx.font=font;ctx.fillText(s,x,y)
 }
 const fade=(!film&&!playing)?1:Math.min(i?clamp((t-start)/.46):1,i===5?1:clamp((end-t-(i===3?1.1:0))/.38));
 ctx.save();ctx.globalAlpha=fade;ctx.translate(x,(phone?h*.167:h*.339)+(1-fade)*16*u);
 text('0'+(i+1)+'   /   '+name.toUpperCase(),0,0,'bold '+(phone?12:17)*u+'px monospace','#ffcb8f');
 const size=(phone?44:74)*u;
 title.split('|').forEach((s,j)=>text(s,-2*u,(j+1.13)*size,(j?'italic ':'')+size+'px Georgia',j?'#ffdda4':'#fffbf4'));
 const body=(phone?16:23)*u;
 ctx.font=body+'px Arial';
 let line='',y=2.13*size+body*2;
 for(let word of copy.split(' ')){
   if(ctx.measureText(line+word).width>(phone?w*.87:421*u)){
    text(line,0,y,ctx.font,'#eee9e1');line='';y+=body*1.36
   }
   line+=word+' '
 }
 text(line,0,y,ctx.font,'#eee9e1');ctx.restore();
 if(film){
  text('Taskuary',x,h*.109,'bold '+32*u+'px Arial');
  text('DEBATE MODE     /     A REAL REVIEW, DRAMATIZED',x,h*.92,16*u+'px monospace','#efdfd2');
  text('taskuary.com',w*.812,h*.92,22*u+'px Arial');
  ctx.fillStyle='#ffce92';ctx.fillRect(0,h-5,w*t/duration,5)
 }else if(!phone&&innerWidth>1100)text('A REAL REVIEW, DRAMATIZED',w*.055+178*w/innerWidth,h*.05+25*w/innerWidth,14*u+'px monospace','#efdfd2');
}
resize();
if(manual){
 window.drawTour=t=>{render(t,true);return canvas.toDataURL('image/jpeg',.96).split(',')[1]};
}else{
 let autoY=-1;
 const position=()=>duration*clamp(scrollY/Math.max(1,document.documentElement.scrollHeight-innerHeight));
 target=at=position();
 addEventListener('resize',resize);
 addEventListener('scroll',()=>{
   if(playing&&Math.abs(scrollY-autoY)<1)return;
   target=position();
   if(playing)setPlay(false);dirty=true
 },{passive:true});
 play.onclick=()=>{if(!playing&&at>=27.96)at=target=0;then=performance.now();setPlay(!playing);dirty=true};
 addEventListener('keydown',e=>{
   if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
   const next=beats[current+(e.key==='ArrowRight'?1:-1)];
   if(next)seek(next[0]+(next[0]===14.1?2.1:next[0]?1.45:0))
 });
 function tick(now){
   const dt=Math.min(.09,(now-then)/1000);then=now;
   if(playing){
    at=target=audible&&!audio.paused?Math.min(duration,audio.currentTime):Math.min(duration,at+dt);jump(at);autoY=scrollY;
    if(at>=duration)setPlay(false);
    dirty=true
   } else if(Math.abs(target-at)>.001){
    at=reduced.matches?target:at+(target-at)*(1-Math.exp(-dt*11));dirty=true
   }
   if(dirty){render(at);dirty=false;if(!playing)setPlay(false)}
   requestAnimationFrame(tick)
 }
 requestAnimationFrame(tick)
}
