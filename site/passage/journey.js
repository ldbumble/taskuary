(async()=>{
const $=s=>document.querySelector(s),canvas=$('canvas'),c=canvas.getContext('2d'),screen=document.createElement('canvas'),gl=screen.getContext('webgl',{alpha:false,antialias:false,preserveDrawingBuffer:true})
const art=new Image;art.src='rooms.png';await art.decode()
const rooms=[
 ['Inbox','39 messages.','One risk.','Somewhere between the emails, chats and tickets, your bakery’s supplier just raised a price.'],
 ['Triage','Butter goes','up 9%.','Taskuary sorts the incoming messages and links the supplier’s email to your bakery’s winter planning task.'],
 ['Analysis','An extra','$540.','Your AI agent checks current usage. Butter rises from $2,000 to $2,180 a month for three months.'],
 ['Review','You decide','what goes out.','Taskuary’s draft asks, “Hi Alex, could you quote a fixed price for December through February at our current weekly volume?”']
]
const clamp=x=>Math.max(0,Math.min(1,x)),ease=x=>(x=clamp(x),x*x*(3-2*x)),manual=location.search.includes('render')
let paint
if(gl){
const program=gl.createProgram()
function shader(kind,src){let s=gl.createShader(kind);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));gl.attachShader(program,s)}
shader(gl.VERTEX_SHADER,'attribute vec2 p; varying vec2 uv; void main(){uv=p*vec2(.5,-.5)+.5;gl_Position=vec4(p,0.,1.);}')
shader(gl.FRAGMENT_SHADER,`precision highp float;
varying vec2 uv;
uniform vec3 eye;
uniform vec2 size;
uniform float pan;
uniform sampler2D atlas;
// Camera rays intersect each room's floor, ceiling, side walls and open door.
void main(){
 vec2 r=(uv-.5)*size+vec2(pan,0.);
 vec3 color=vec3(.04);
 for(int i=0;i<4;i++){
  float z=1.+float(i)*.88-eye.z;
  if(z<=0.)continue;
  vec2 at=eye.xy+r*z;
  if(i<3 && abs(at.x)<66. && at.y<120. && at.y> -141.)continue;
  vec2 plane=(vec2(r.x>0.?298.:-298.,r.y>0.?120.:-161.)-eye.xy)/(r+vec2(.000001));
  float d=min(z,min(plane.x,plane.y));
  vec2 tex=(eye.xy+r*d)/max(.001,1.-z+d);
  vec2 off=vec2(mod(float(i),2.)*836.+418.,floor(float(i)*.5)*471.+234.);
  color=texture2D(atlas,(off+clamp(tex,vec2(-416.,-232.),vec2(416.,233.)))/vec2(1672.,941.)).rgb;
  float outside=max(abs(tex.x)/416.,abs(tex.y)/231.);
  
  float plank=(eye.x+r.x*d)/31.;
  float grain=.9+.06*cos(100.*plank+5.*sin(d*9.))+.04*sin(30.*plank);
  vec3 oak=vec3(.27,.18,.12)*grain*(.68+.32*smoothstep(.0,.055,fract(plank)));
  color=mix(color,r.y>0.?oak:vec3(.06,.048,.03),smoothstep(.94,1.18,outside));
  color=mix(color,vec3(.94,.68,.4),.23*smoothstep(.92,2.5,d));
  break;
 }
 gl_FragColor=vec4(color,1.);
}`)
gl.linkProgram(program);gl.useProgram(program)
gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW)
let pos=gl.getAttribLocation(program,'p');gl.enableVertexAttribArray(pos);gl.vertexAttribPointer(pos,2,gl.FLOAT,false,0,0)
gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,art)
for(let key of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,key,gl.CLAMP_TO_EDGE)
gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
paint=(x,y,z,w,h,pan)=>{gl.uniform1f(gl.getUniformLocation(program,"pan"),pan);gl.viewport(0,0,screen.width,screen.height);gl.uniform3f(gl.getUniformLocation(program,'eye'),x,y,z);gl.uniform2f(gl.getUniformLocation(program,'size'),w,h);gl.drawArrays(gl.TRIANGLES,0,3);c.drawImage(screen,0,0)}
}
const marks=[0,7,14,21],reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
let sent=false,at=0,goal=0,playing=false,index=-1
function resize(){
 const density=Math.min(2,devicePixelRatio,2048/innerWidth)
 canvas.width=screen.width=Math.round(innerWidth*density);canvas.height=screen.height=Math.round(innerHeight*density)
}
resize()
function draw(t,clock=t){
const W=canvas.width,H=canvas.height,M=W/H<1.15,unit=M?Math.min(W/420,H/660):Math.min(W/1440,H/810)
let i=Math.min(3,Math.floor(t/7)),u=(t-i*7)/7,k=i===3?0:ease((u-.51)/.49)
let z=.88*i+.10*ease(u/.82)+.78*k,ex=14*Math.sin(z*3.57),ey=2*Math.sin(z*7)
let h=Math.min(456,810*H/W),w=h*W/H
c.save()
let pan=M?Math.min(150,(810-w)*.46)*aForMobile():0
function aForMobile(){return (i===0?1:ease(u/.18))*(i===3?1:1-ease((u-.41)/.35))}
if(paint)paint(ex,ey,z,w,h,pan)
else {let n=Math.min(3,i+Math.round(k));c.drawImage(art,n%2*836+418-w/2,Math.floor(n/2)*471+234-h/2,w,h,0,0,W,H)}
const gradient=(x,y,points)=>{let g=c.createLinearGradient(0,0,x,y);for(let [p,v] of points)g.addColorStop(p,'rgba(10,9,6,'+v+')');c.fillStyle=g;c.fillRect(0,0,W,H)}
let a=(i===0?1:ease(u/.12))*(i===3?1:1-ease((u-.54)/.19))
if(!M)gradient(W,0,[[0,.72*a],[.31,.55*a],[.6,0]])
gradient(0,H,[[0,.57],[.22,.02],[.45,M?.32:0],[.74,M?.83:.03],[1,.85]])
// Sunlit dust in world coordinates
for(let j=1;j<360;j++){
 let d=((j*.61803399*4-z+4)%4);if(d<.09||d>1.1)continue
 let X=(.5+(Math.sin(j*13)*264+18*Math.sin(clock*.43+j)-ex)/d/w-pan/w)*W,Y=(.5+(Math.cos(j*5)*130+10*Math.cos(clock*.32+j)-ey)/d/h)*H
 if(X<0||Y<0||X>W||Y>H)continue
 c.globalAlpha=.52*ease((d-.09)/.23)*(.6+.4*Math.cos(j+clock));c.fillStyle='#ffe0aa';c.beginPath();c.arc(X,Y,Math.min(4,.85/d)*unit,0,Math.PI*2);c.fill()
}
c.globalAlpha=1
// Folded stationery passes through the aperture ahead of the camera.
if(i<3&&u>.38){
 let p=ease((u-.38)/.6),d=.42+.92*p-.78*k
 let X=(.5+(136*(1-p)+24*Math.sin(p*6))/w/d-pan/w)*W,Y=(.5+(39*(1-p)-41*Math.sin(p*Math.PI))/h/d)*H
 c.save();c.globalAlpha=ease((u-.38)/.14)*(1-ease((u-.80)/.16));c.translate(X,Y);c.rotate(.25*Math.cos(p*7)-.1);c.scale(W/w/d,W/w/d)
 const face=(color,...pts)=>{c.fillStyle=color;c.beginPath();pts.forEach(([x,y])=>c.lineTo(x,y));c.closePath();c.fill()}
 c.shadowColor='#30190070';c.shadowBlur=20*unit
 face('#c19b70',[-23,-14],[23,-14],[23,14],[-23,14])
 face('#f6dfb9',[-23,14],[0,-1],[23,14])
 face('#ffefd5',[-23,-14],[23,-14],[0,4])
 c.fillStyle='#8b3018';c.beginPath();c.arc(0,3,3.1,0,7);c.fill();c.restore()
}
let n=i===3&&(sent||((manual||playing)&&t>=25.55))?4:i
let [name,first,second,desc]=rooms[n]||['Complete','Reply sent.','Task closed.','Taskuary takes the bakery task off your list. This was a simulation. No email was sent.']
c.globalAlpha=a;c.translate(.07*W,(M?.36:.28)*H+25*(1-a)*unit);c.scale(unit,unit)
function label(s,x,y,font,color='#fffaf1'){c.font=font;c.fillStyle=color;c.fillText(s,x,y)}
let size=M?Math.min(50,H/unit*.072):88
c.letterSpacing='2px';label('0'+(i+1)+'   /   '+name.toUpperCase(),2,0,(M?11:14)+'px "Segoe UI Semibold"','#ffdfa3')
c.letterSpacing=M?'-2px':'-4px'
label(first,0,size*1.21,size+'px Georgia');label(second,0,size*2.2,'italic '+size+'px Georgia')
c.letterSpacing='0px';let line='',y=size*2.2+(M?34:52),font=(M?16:21)+'px "Segoe UI"';c.font=font
for(let word of desc.split(' ')){if(c.measureText(line+word).width>(M?350:475)){label(line,1,y,font);y+=M?23:30;line=''}line+=word+' '}label(line,1,y,font)
c.restore()
if(manual){
 c.save();c.scale(unit,unit);let width=W/unit,height=H/unit
 label('Taskuary',width*.05,64,'600 26px "Segoe UI"')
 label('BAKERY    /    DEMO',width*.95-134,60,'13px "Segoe UI Semibold"')
 rooms.forEach(([s],j)=>{let x=width*(.05+j*.21);label('0'+(j+1)+'    '+s,x,height-63,'15px "Segoe UI"',i===j?'#ffdfa3':'#fff');c.fillStyle='#ffffff60';c.fillRect(x,height-43,width*.19,1);c.fillStyle='#ffdfa3';c.fillRect(x,height-43,width*.19*clamp(t/7-j),2)})
 label('Scroll   ↓',width*.89,height-50,'15px "Segoe UI"')
 if(i===3&&n===3&&t>21.6){c.translate(width*.07,height*.735);c.fillStyle='#fff8eb';c.beginPath();c.roundRect(0,0,217,48,30);c.fill();label('Approve demo reply  ↗',24,30,'16px "Segoe UI Semibold"','#27190d');let p=ease((t-24.2)/1.3);if(p){c.globalAlpha=p;c.translate(291-130*p,99-70*p);c.fillStyle='#191713';c.strokeStyle='#fff';c.lineWidth=2;let path=new Path2D('M0 0L3 32L11 23L19 37L25 33L16 19L30 17Z');c.fill(path);c.stroke(path)}}
 c.restore()
}
if(!manual){
 $('#approve').style.top=((M?.36:.28)*H+(y+24)*unit)*innerHeight/H+'px'
 if(index!==n){index=n;$('#live').textContent=[name,first,second,desc].join(' ')}
 $('#approve').hidden=n!==3||u<.07
 document.querySelectorAll('nav button').forEach((b,j)=>{b.setAttribute('aria-current',j===i);b.style.setProperty('--p',100*clamp(t/7-j)+'%')})
}
}
$('#error').hidden=true
if(manual){window.drawTour=t=>{draw(t);return canvas.toDataURL('image/jpeg',.96).split(',')[1]};return}
let play=$('#play'),audio=$('audio'),sound=$('#sound'),audible=false
const extent=()=>document.documentElement.scrollHeight-innerHeight
function toggle(on){playing=on;play.textContent=on?'Ⅱ':'▶';play.setAttribute('aria-label',on?'Pause tour':'Play tour');audio.pause();if(on&&audible){audio.currentTime=at;audio.play().catch(()=>{})}}
function jump(j){toggle(false);sent=false;goal=marks[j]+(j?1:0);scrollTo(0,extent()*goal/28)}
rooms.forEach(([name],i)=>{let b=document.createElement('button');b.textContent=name;b.onclick=()=>jump(i);$('nav').append(b)})
play.onclick=()=>{if(at>=24.85){sent=false;goal=at=0}toggle(!playing)}
sound.onclick=()=>{audible=!audible;sound.textContent=audible?'Sound on':'Sound off';sound.setAttribute('aria-pressed',audible);toggle(playing)}
$('#approve').onclick=()=>{sent=true;toggle(false);draw(at)}
onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();jump(Math.max(0,Math.min(3,Math.floor(at/7)+(e.key==='ArrowLeft'?-1:1))))}}
for(let event of ['wheel','touchstart','pointerdown','keydown'])addEventListener(event,e=>{if(playing&&!e.target.closest?.('button'))toggle(false)},{passive:true})
onscroll=()=>{if(!playing)goal=28*clamp(scrollY/extent())}
onresize=()=>{resize();onscroll();draw(at)}
let last=performance.now(),rendered=-1
function loop(now){
 let dt=Math.min(.1,(now-last)/1000);last=now
 if(playing){goal=at=Math.min(28,at+dt);scrollTo(0,extent()*at/28);if(at>=24.9&&!sent){toggle(false)}else if(at>=28){toggle(false)}}
 else if(reduced||Math.abs(goal-at)<.002)at=goal
 else at+=(goal-at)*(1-Math.exp(-dt*6))
 if(at<20)sent=false
 if(at!==rendered||(!reduced&&now-(loop.time||0)>50)){draw(at,reduced?0:now/1000);rendered=at;loop.time=now}
 requestAnimationFrame(loop)
}
onscroll();requestAnimationFrame(loop)
})().catch(e=>{document.querySelector('#error').textContent='Tour unavailable. Open the sample inbox above.';console.error(e)})
