import * as T from 'three';
import { RoundedBoxGeometry } from '../workspace/vendor/RoundedBoxGeometry.js';

const tau=Math.PI*2;
const clamp=x=>Math.max(0,Math.min(1,x));
function smooth(x){x=clamp(x);return x*x*(3-2*x)}
export function studio(){
 const renderer=new T.WebGLRenderer({antialias:true,alpha:false});
 renderer.shadowMap.enabled=true;
 renderer.shadowMap.type=T.PCFSoftShadowMap;
 renderer.shadowMap.autoUpdate=false;
 renderer.shadowMap.needsUpdate=true;
 const scene=new T.Scene(), camera=new T.PerspectiveCamera(38,1,.04,150);
 scene.background=new T.Color('#162643');
 let seed=51;
 const rand=()=>((seed=seed*16807%2147483647)/2147483647);
 const palette=new Map();
 function material(color){
   if(color.isMaterial)return color;
   if(!palette.has(color))palette.set(color,new T.MeshStandardMaterial({color,roughness:.44,metalness:.14}));
   return palette.get(color);
 }
 const basic=color=>new T.MeshBasicMaterial({color});
 const group=(parent,x=0,y=0,z=0)=>{const g=new T.Group();g.position.set(x,y,z);parent.add(g);return g};
 function mesh(p,geo,c,x,y,z){
   let m=new T.Mesh(geo,material(c));p.add(m);m.position.set(x,y,z);
   m.castShadow=m.receiveShadow=!m.material.isMeshBasicMaterial;return m;
 }
 const unit=new T.BoxGeometry(), sphere=new T.SphereGeometry(1,32,20);
 function box(p,x,y,z,w,h,d,c,r=0){
   if(r)return mesh(p,new RoundedBoxGeometry(w,h,d,3,r),c,x,y,z);
   let m=mesh(p,unit,c,x,y,z);m.scale.set(w,h,d);return m;
 }
 function ball(p,x,y,z,w,h,d,c){const m=mesh(p,sphere,c,x,y,z);m.scale.set(w,h,d);return m}
 function cyl(p,x,y,z,r,h,c,b=r){return mesh(p,new T.CylinderGeometry(r,b,h,48),c,x,y,z)}
 function plane(p,x,y,z,w,h,c){return mesh(p,new T.PlaneGeometry(w,h),c,x,y,z)}
 function texture(w,h,draw){
   const a=document.createElement('canvas');a.width=w;a.height=h;
   draw(a.getContext('2d'),w,h);
   const map=new T.CanvasTexture(a);map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;return map;
 }
 function halo(p,x,y,z,w,h,color,opacity){
   const map=texture(128,128,c=>{let g=c.createRadialGradient(64,64,0,64,64,64);g.addColorStop(0,'white');g.addColorStop(.3,'#ffffff80');g.addColorStop(1,'#ffffff00');c.fillStyle=g;c.fillRect(0,0,128,128)});
   const s=new T.Sprite(new T.SpriteMaterial({map,color,transparent:true,opacity,depthWrite:false,blending:T.AdditiveBlending}));
   p.add(s);s.scale.set(w,h,1);s.position.set(x,y,z);return s;
 }
 function light(p,x,y,z,color,power,reach){
   const l=new T.PointLight(color,power,reach);l.position.set(x,y,z);p.add(l);return l;
 }
 const black='#1c2430',brass='#cd8849',ivory='#ffedc8',mint=basic('#90ffed'),amber=basic('#ffb65a'),warm=basic('#fff2bf');
 scene.add(new T.HemisphereLight(0xffe5d5,0xaa8bb1,1.02));
 const key=new T.DirectionalLight(0xffc494,2.15);
 key.position.set(-4,6,4);key.castShadow=true;
 Object.assign(key.shadow.camera,{left:-8,right:8,bottom:-7,top:7,near:.2,far:22});
 key.shadow.mapSize.set(2048,2048);key.shadow.normalBias=.008;key.shadow.bias=-.0002;
 scene.add(key);
 const rim=new T.DirectionalLight(0x94caff,1.98);rim.position.set(2,3,-6);scene.add(rim);
 // Painted sky, layered ridgelines, and a city with individually lit windows.
 const sky=texture(4096,1536,(c,w,h)=>{
   let g=c.createLinearGradient(0,0,0,h);
   ['#111532','#364471','#737bac','#eb998a','#ffcb8a','#66739c','#131f39'].forEach((v,i)=>g.addColorStop([0,.23,.39,.49,.55,.68,1][i],v));
   c.fillStyle=g;c.fillRect(0,0,w,h);
   for(let i=0;i<900;i++){c.fillStyle='rgba(255,245,220,'+rand()*.9+')';c.fillRect(rand()*w,rand()*h*.4,2,2)}
   for(let i=0;i<130;i++){
     c.fillStyle='rgba(255,188,160,.052)';c.beginPath();c.ellipse(rand()*w,410+rand()*400,rand()*290,rand()*11,-.03,0,tau);c.fill();
   }
   for(let layer=0;layer<4;layer++){
     c.fillStyle=['#997488','#7a6583','#525879','#323e63'][layer];
     c.beginPath();c.moveTo(0,h);let noise=0;
     for(let x=0;x<=w;x+=3){noise=noise*.95+(rand()-.5)*7;c.lineTo(x,796+layer*52+noise+39*Math.sin(x/250+layer)+24*Math.cos(x/95+layer*2))}
     c.lineTo(w,h);c.fill()
   }
   for(let l=0;l<3;l++)for(let x=0;x<w;){
     let y=830+rand()*190+l*100,ww=25+rand()*70;
     c.fillStyle=['#465174','#303e60','#1d2b49'][l];c.fillRect(x,y,ww,h);
     if(rand()<.28)c.fillRect(x+ww*.4,y-38,2,40);
     for(let i=6;i<ww-4;i+=10)for(let j=y+6;j<1350;j+=12)if(rand()<.23){
       c.fillStyle=rand()<.6?'#ffc888':'#92b9cf';c.fillRect(x+i,j,5,4)
     }
     x+=ww-2;
   }
 });
 plane(scene,0,5,-32,106,40,new T.MeshBasicMaterial({map:sky}));
 const moon=group(scene,3.15,7.32,-24);
 ball(moon,0,0,0,1.09,1.09,1.09,basic('#fff1c5'));halo(moon,0,0,1.1,8,8,'#ffe7aa',.37);
 for(let i=-5;i<=5;i++)box(scene,i*3.3,3,-5.4,.105,25,.2,black);
 for(const y of [.1,4.85])box(scene,0,y,-5.4,36,.14,.22,black);
 box(scene,0,.06,-5.05,36,.17,.85,'#784435');
 box(scene,0,-1.1,0,54,.18,80,'#392b31');
 // Long walnut drafting table.
 const grain=texture(2048,512,(c,w,h)=>{
   c.fillStyle='#955538';c.fillRect(0,0,w,h);
   for(let i=0;i<2600;i++){
     let y=rand()*h;c.strokeStyle=rand()<.6?'#3316201c':'#ffd0a416';c.lineWidth=.3+rand()*1.6;
     c.beginPath();c.moveTo(0,y);c.bezierCurveTo(w*.45,y+rand()*16-8,w*.7,y+rand()*11-5,w,y);c.stroke()
   }
 });
 const wood=new T.MeshStandardMaterial({map:grain,roughness:.54});
 box(scene,0,.83,0,13,.26,3.65,wood,.075);
 box(scene,0,.674,.03,12.7,.08,3.5,black);
 box(scene,0,.68,1.79,12.6,.018,.01,amber);
 for(const x of [-5.9,-.42,.42,5.9])box(scene,x,-.18,0,.19,1.75,2.6,black,.05);
 const contact=texture(128,128,c=>{let g=c.createRadialGradient(64,64,0,64,64,64);g.addColorStop(0,'#130815');g.addColorStop(.55,'#180e1bae');g.addColorStop(1,'#12091c00');c.fillStyle=g;c.fillRect(0,0,128,128)});
 function shadow(p,x,z,w,d,y=.965){
   const s=plane(p,x,y,z,w,d,new T.MeshBasicMaterial({map:contact,transparent:true,depthWrite:false}));s.rotation.x=-Math.PI/2;
 }
 function plant(x,y,z,scale){
   const g=group(scene,x,y,z);g.scale.setScalar(scale);
   cyl(g,0,.32,0,.4,.64,'#b35938',.31);cyl(g,0,.61,0,.42,.09,'#d47d4f');cyl(g,0,.665,0,.38,.01,'#372534');
   for(let i=0;i<22;i++){
    const a=i*2.4,k=group(g,0,.62,0);k.rotation.y=a;
    k.rotation.z=.2+rand();
    const len=.82+rand()*.7;
    ball(k,0,len*.56,0,.14,len*.58,.055,['#347360','#27554c','#537853'][i%3]).rotation.y=i*.2;
   }
 }
 for(const s of [-1,1]){
   plant(5.73*s,.96,-.75,1.05);plant(3.9*s,.15,-4.9,1.6);
   shadow(scene,5.73*s,-.75,1.6,1.5);
   // Ribbed brass reading lights and cloth-bound journals.
   const g=group(scene,s*4.6,.96,-.75);
   cyl(g,0,.06,0,.4,.12,black);cyl(g,0,1,0,.044,2,brass);
   cyl(g,0,2.01,0,.18,.1,brass);cyl(g,0,1.77,0,.32,.54,'#dc7b33',.66);
   cyl(g,0,1.495,0,.645,.038,warm);halo(g,0,1.465,.44,1.7,1.05,'#ff9c3a',.52);
   light(g,0,1.21,0,0xff9d50,3.1,3.8);
   for(let i=0;i<3;i++){
    const b=group(scene,4.85*s,1.03+i*.148,.54);b.rotation.y=s*.14*i;
    box(b,0,0,0,1,.145,.76,['#263c46','#b6603c','#224d52'][i],.026);
    box(b,.028,0,.016,.96,.093,.745,'#ddbb90',.012);
   }
   shadow(scene,4.85*s,.54,2,1.5);
 }
 // Front edge, drawer pulls and pendant lights give the wide shot a foreground.
 for(const s of [-1,1]){
   for(const x of [1.52,4.18]){
    box(scene,s*x,.397,.05,2.52,.48,3.34,wood,.045);
    box(scene,s*x,.4,1.74,.54,.066,.08,brass,.03);
   }
   box(scene,s*5.94,-.1,0,.42,1.95,2.92,wood,.07);
   plant(s*6.72,-1,2.85,1.62);
   for(let j=0;j<2;j++){
    let x=s*(5.25-j*.73),y=3.65+j*.57;
    cyl(scene,x,y+3,-2.16,.022,5.82,black);
    cyl(scene,x,y+.14,-2.16,.084,.22,brass);
    ball(scene,x,y-.11,-2.16,.21,.24,.21,warm);
    halo(scene,x,y-.11,-1.92,1.4,1.4,'#ffad57',.46);
   }
 }
 const softbox=texture(512,256,(c,w,h)=>{
   c.fillStyle='#596480';c.fillRect(0,0,w,h);
   c.fillStyle='#ffecd7';c.fillRect(52,42,100,74);c.fillRect(204,78,24,94);
   c.fillStyle='#e7f9ff';c.fillRect(350,37,112,86);
 });
 softbox.mapping=T.EquirectangularReflectionMapping;
 scene.environment=softbox;scene.environmentIntensity=.36;
 const screens=[];
 function display(p,x,y,z,w,h){
   const tex=texture(864,540,()=>{});const screen=plane(p,x,y,z,w,h,new T.MeshBasicMaterial({map:tex}));
   return {tex,c:tex.image.getContext('2d'),screen};
 }
 function paint({tex,c},side,t){
   const color=side<0?'#83f0d5':'#ffc47c';
   c.fillStyle='#111f2a';c.fillRect(0,0,864,540);
   c.fillStyle=color;c.font='bold 32px monospace';c.fillText(side<0?'01   /   CODEX':'02   /   CLAUDE',52,74);
   c.fillStyle='#f8f1d8';c.font='bold 58px Arial';
   c.fillText(side<0?(t<15?'Release checks':'8 parallel groups'):(t<10?'Reviewing…':'20 min limit'),50,162);
   if(side<0){
    for(let i=0;i<8;i++)for(let j=0;j<16;j++){
     const k=smooth((t-14-i*.08)/1.4),v=(i*16+j);
     let x=52+v*5.92*(1-k)+j*47*k,y=217+32*i*k;
     c.fillStyle=(t<14?v<t/14*128:j<(t-14.6)*(4.65+i%3*.57))?color:'#354b54';
     c.fillRect(x,y,4+37*k,18);
    }
    c.globalAlpha=1-smooth((t-14)/.6);
    for(let i=0;i<3;i++){
     c.fillStyle=i===0?color:'#47606d';c.font='35px monospace';c.fillText(['01   Test suite','02   Clean installs','03   Package build'][i],54,317+i*65);
    }
    c.globalAlpha=1;
   }else{
     c.lineWidth=20;c.lineCap='round';
     for(let i=0;i<2;i++){
       c.strokeStyle=i?'#ff9568':color;c.beginPath();c.moveTo(65,256+i*135);
       c.lineTo(65+(i?710:238)*smooth((t-8.3-i*.4)/1.4),256+i*135);c.stroke();
       c.fillStyle='#eedcc4';c.font='bold 32px monospace';c.fillText(i?'ESTIMATE    60–120 MIN':'TARGET    20 MIN',53,319+i*135);
     }
   }
   tex.needsUpdate=true;
 }
 function desk(s){
   const g=group(scene,s*1.61,0,-.63);g.rotation.y=-s*.15;
   box(g,0,1.005,0,.88,.09,.55,black,.04);box(g,0,1.39,0,.19,.73,.16,'#455569',.027);
   box(g,0,1.985,0,2.37,1.52,.17,'#1b2229',.075);
   box(g,0,1.985,.074,2.31,1.46,.045,'#080f18',.025);
   const panel=display(g,0,1.99,.1,2.21,1.37);screens.push(panel);
   light(g,0,1.86,.5,s<0?0x80ffe0:0xffaf71,1.1,2.8);
   shadow(g,0,0,2.1,1.5);
   box(g,0,.975,.986,2.11,.028,.866,'#233237',.014);
   box(g,0,1.029,.98,1.64,.095,.5,black,.04);
   for(let i=0;i<12;i++)for(let j=0;j<4;j++){
    if(j===3&&i>3&&i<8)continue;
    box(g,(i-5.5)*.13+(j===3&&i===3?.26:0),1.091,.814+j*.112,j===3&&i===3?.626:.113,.047,.095,i===11&&j===3?brass:'#73848a',.01)
   }
   shadow(g,0,.98,2.5,1);
 }
 const bots=[];
 function robot(s){
   const c=s<0?'#88e1cc':'#eb8850',glow=s<0?mint:amber;
   const g=group(scene,s*3.55,.96,.28);g.rotation.y=-s*.32;
   const head=group(g,0,1.14,0);
   light(g,-s*.88,1.65,1.5,s<0?0x8affed:0xffdf97,2.45,3.55);
   light(g,s*.44,1.82,-.56,0xffab65,1.4,2.2);
   box(head,0,0,0,1.16,.83,.85,c,.22);
   box(head,0,.004,.264,1.065,.745,.39,black,.19);
   box(head,0,.022,.328,1.01,.675,.32,new T.MeshPhysicalMaterial({color:'#081420',metalness:.58,roughness:.22,clearcoat:1}),.155);
   const eyes=[],arms=[];
   for(const j of [-1,1]){
     eyes.push(box(head,j*.184,.038,.49,.078,.18,.027,glow,.036));
     halo(head,j*.184,.038,.51,.33,.44,s<0?'#5effeb':'#ffad44',.21);
     cyl(head,j*.576,0,0,.195,.084,black).rotation.z=Math.PI/2;
     cyl(head,j*.625,0,0,.139,.024,c).rotation.z=Math.PI/2;
     cyl(head,j*.645,0,0,.081,.018,glow).rotation.z=Math.PI/2;
     const arm=group(g,j*.35,.624,0);
     ball(arm,0,0,0,.117,.12,.12,black);
     box(arm,j*.06,-.14,.06,.195,.35,.23,c,.094);
     ball(arm,j*.06,-.35,.105,.114,.12,.12,black);
     arm.rotation.x=-.39;arms.push(arm);
     box(g,j*.172,.1,.05,.306,.198,.48,black,.088)
   }
   cyl(g,0,.734,0,.17,.23,black);box(g,0,.441,0,.664,.542,.51,ivory,.15);
   box(g,0,.47,.257,.372,.14,.024,black,.012);
   for(let i=0;i<4;i++)box(g,-.12+i*.08,.47,.272,.043,.06,.013,i===3?'#46433c':glow);
   cyl(head,.32,.505,-.076,.025,.246,brass);ball(head,.32,.644,-.076,.066,.066,.066,glow);
   shadow(g,0,0,1.81,1.22,.007);bots.push({head,s,eyes,arms})
 }
 for(const s of [-1,1]){desk(s);robot(s)}
 // A pair of ceramic espresso cups with inset coffee and glazed rims.
 for(const s of [-1,1]){
   const g=group(scene,s*3.03,.96,1.17);
   const glaze=new T.MeshPhysicalMaterial({color:s<0?'#df9c59':'#55a49d',roughness:.24,clearcoat:1});
   cyl(g,0,.167,0,.175,.327,glaze,.148);
   cyl(g,0,.334,0,.153,.008,'#342023');
   mesh(g,new T.TorusGeometry(.163,.012,12,48),glaze,0,.336,0).rotation.x=Math.PI/2;
   mesh(g,new T.TorusGeometry(.084,.024,12,36),glaze,s*.17,.195,0);
   shadow(g,0,0,.72,.68,.011)
 }
 const timer=group(scene,0,1.405,1.12);
 box(timer,0,0,0,1.76,.84,.54,'#e6b478',.108);
 box(timer,0,0,.244,1.641,.731,.106,black,.053);
 cyl(timer,.51,.455,0,.137,.088,'#cb5433');
 for(const x of [-.62,.62])box(timer,x,-.413,0,.19,.085,.33,black,.03);
 shadow(scene,0,1.12,2.7,1.3);
 const face=display(timer,0,0,.299,1.55,.651);
 const dots=[];
 for(let i=0;i<110;i++){
   let m=ball(scene,rand()*15-7.5,rand()*5,rand()*6-4,.006,.006,.006,basic(rand()<.5?'#ffeecc':'#cf9066'));
   dots.push([m,m.position.y])
 }
 function update(t){
   screens.forEach((d,i)=>paint(d,i*2-1,t));
   bots.forEach(({s,head,eyes,arms})=>{
    let response=smooth((t-(s<0?5:9))/1.05)-smooth((t-(s<0?10:15))/1.8);
    head.rotation.y=-s*(.15+.3*response+.09*Math.sin(t*1.68+s));
    head.rotation.x=.07+.07*Math.sin(t*2.36+s)+response*.11;
    head.rotation.z=.055*Math.cos(t*2.23+s)+s*response*.11;
    head.position.y=1.14+.024*Math.sin(t*2.8);
    eyes.forEach(o=>o.scale.y=1-.94*Math.pow(Math.max(0,Math.cos(2.11*t+s)),104));
    arms.forEach((o,i)=>{o.rotation.x=-.39-response*(i===(s<0?1:0)?1.08:.25)+.09*Math.sin(t*6+i*3);o.rotation.z=(i*2-1)*(.13+response*.25)})
   });
   const {c,tex}=face,secs=Math.floor(1533*smooth((t-15.3)/4.1));
   const n=t<15.3?1200:secs;
   c.fillStyle='#131d20';c.fillRect(0,0,864,540);
   c.fillStyle=n>1200?'#ff9871':'#ffdb92';c.textAlign='center';
   c.font='bold 64px monospace';c.fillText(t<15.3?'RELEASE LIMIT':'REHEARSAL',432,106);
   c.save();c.scale(1,1.45);c.font='bold 261px monospace';
   c.fillText(String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0'),432,304);c.restore();tex.needsUpdate=true;
   dots.forEach(([o,y],i)=>{o.position.y=y+.16*Math.sin(t*.6+i)});
 }
 // Camera positions and points of interest in world space, in seconds.
 const route=[
  [0, 5.45,4.95,14.7, 0,1.7,0, 38],
  [2.98,2.85,3.9,12.85, 0,1.7,0, 38],
  [5.4,-1.04,2.48,4.96, -2.43,1.94,.03, 37],
  [7.7,-2.78,2.16,4.67, -2.31,1.94,0, 37],
  [10.2,2.85,2.64,5.72, 2.46,1.91,0, 36],
  [12.9,1.62,2.23,5.55, 2.43,1.97,0, 36],
  [15,-1.76,2.16,3.28,-1.75,1.99,-.58, 36],
  [17.4,-1.05,2.27,3.13, -1.72,1.995,-.54,36],
  [19.4,-.64,1.93,4.54, -.071,1.44,1.25, 35],
  [22,.46,1.67,4.32, -.063,1.43,1.27, 35],
  [24.4,-2.32,3.23,12.8,0,1.79,0,38],
  [28,-4.38,4.52,14.3,0,1.75,0,38]
 ];
 function pose(t){
   let i=route.findIndex(r=>r[0]>t);if(i<0)i=route.length-1;
   const a=route[i-1], b=route[i], k=clamp((t-a[0])/(b[0]-a[0]));
   // Limit tangents at direction changes so the dolly never overshoots a desk.
   const p=a.map((x,j)=>{
    const before=route[i-2],after=route[i+1],span=b[0]-a[0];
    const speed=(b[j]-x)/span;
    function tangent(r,s){
      if(!r||!s)return speed*.42;
      const adjacent=(s[j]-r[j])/(s[0]-r[0]);
      return adjacent*speed>0?2*adjacent*speed/(adjacent+speed):0;
    }
    return x+(b[j]-x)*smooth(k)+span*k*(1-k)*((1-k)*tangent(before,a)-k*tangent(b,after));
   });
   return p.slice(1);
 }
 // Depth-based lens blur keeps nearby objects sharp as the camera changes focus.
 const target=new T.WebGLRenderTarget(1,1,{samples:renderer.capabilities.maxSamples>=4?4:0});
 target.depthTexture=new T.DepthTexture(1,1);
 const post=new T.Scene(),quadCam=new T.OrthographicCamera(-1,1,1,-1,0,2);
 const shader=new T.ShaderMaterial({
  uniforms:{rgb:{value:target.texture},depth:{value:target.depthTexture},distanceToDesk:{value:6},size:{value:new T.Vector2()},time:{value:0}},
  vertexShader:'varying vec2 coord; void main(){coord=uv; gl_Position=vec4(position.xy,0.,1.);}',
  fragmentShader:`
  varying vec2 coord;
  uniform sampler2D rgb,depth;
  uniform vec2 size;
  uniform float distanceToDesk,time;
  void main(){
    vec2 uv=coord;
    float z=texture2D(depth,uv).r;
    float range=6./(150.-z*149.96);
    float coc=clamp(abs(1.-distanceToDesk/range)-.18,0.,1.);
    float radius=coc*min(17.,52./distanceToDesk);
    vec2 px=vec2(1./size.x,1./size.y)*(size.y/1080.);
    vec3 col=texture2D(rgb,uv).rgb;
    vec3 sum=col;
    if(radius>.35){
      vec2 disk=vec2(.0,1.);
      for(int i=1;i<=22;i++){
        disk=mat2(-.7374,-.6755,.6755,-.7374)*disk;
        vec2 off=disk*sqrt(float(i)/22.)*px*radius;
        vec3 tap=texture2D(rgb,uv+off).rgb;
        sum+=tap;
      }
      col=sum/23.;
    }
    vec3 air=vec3(.018,.026,.066);
    col=col*1.06+air*.25;
    col*=1.-.46*dot(uv-.5,uv-.5);
    gl_FragColor=vec4(col,1.);
    #include <colorspace_fragment>
    gl_FragColor.rgb+=.016*(fract(sin(dot(gl_FragCoord.xy+time,vec2(12.9898,78.233)))*43758.5453)-.5);
  }`
 });
 post.add(new T.Mesh(new T.PlaneGeometry(2,2),shader));
 return {canvas:renderer.domElement,resize(w,h){renderer.setSize(w,h,false);camera.aspect=w/h;target.setSize(w,h);shader.uniforms.size.value.set(w,h)},
   render(t){
    update(t);
    let [x,y,z,a,b,c,fov]=pose(t);
    const ratio=camera.aspect,phone=ratio<1.12;
    const distance=phone?Math.max(1.11,1.12/ratio):Math.max(1,1.64/ratio);
    camera.position.set(a+(x-a)*distance,b+(y-b)*distance,c+(z-c)*distance);
    camera.fov=fov;camera.lookAt(a,b,c);
    camera.setViewOffset(1000*ratio,1000,phone?0:-ratio*171,phone?-161:0,1000*ratio,1000);
    renderer.setRenderTarget(target);renderer.render(scene,camera);renderer.setRenderTarget(null);
    shader.uniforms.distanceToDesk.value=camera.position.distanceTo(new T.Vector3(a,b,c));shader.uniforms.time.value=t;renderer.render(post,quadCam)
   }};
}

