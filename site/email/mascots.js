// Shared pixel artwork. Each frame is an indexed bitmap with transparent color zero.
export const crew = {
  pip:  ['Pip','Inbox','Inbox assistant','courier','lagoon'],
  miso: ['Miso','Reports','Reporting agent','formal','cherry'],
  echo: ['Echo','Replies','Reply assistant','royal','grape'],
  fig:  ['Fig','Calendar','Scheduling agent','pilot','honey'],
  byte: ['Byte','Code','Coding agent','beanie','ocean'],
  dot:  ['Dot','Tasks','Task coordinator','bloom','rose']
};
export const outfits = ['courier','royal','beanie','pilot','bloom','formal'];
export const colors = { lagoon:'#117577',grape:'#6844bf',cherry:'#c53847',honey:'#a96309',ocean:'#2168bd',rose:'#bc3879' };

const basePalette = ['000000','23213c','fffdf3','ffd568','ff8862','f45654','af3454','514667','8a88ae','b8bfd9','dcf4fa','ffafbb','326352','58bc7e','a0e782','efe4cc','ffb136','aa572c','694cbb','9773ef','cfb4ff','488dde','76e1da','1b9293','ffc8de','f981b2','99506c'];
const themes = {
  lagoon:['1b9293','76e1da','15505a'], grape:['7550d1','c4a4ff','4b2e91'],
  cherry:['de4655','ff9b86','8e2b51'], honey:['ed992a','ffe496','8b4a20'],
  ocean:['367ddc','91d5ff','203d8c'], rose:['e3639b','ffbddb','a03773']
};

const size=48, scale=4, w=size*scale;

function draw(name,outfit,f) {
  const pixels = new Uint8Array(size*size);
  function box(x,y,a,b,c) {
    for(let j=y;j<y+b;j++) for(let i=x;i<x+a;i++){
      if(i<0||i>=size||j<0||j>=size) throw Error([i,j]);
      pixels[j*size+i]=c;
    }
  }
  function round(x,y,a,b,c,r=2) {
    for(let j=0;j<b;j++){
      const n=Math.min(j,b-1-j);
      const inset=n>=r?0:Math.round(r-Math.sqrt(r*r-(r-n)**2));
      box(x+inset,y+j,a-2*inset,1,c);
    }
  }
  function blob(x,y,a,b,c,r=3) {
    round(x,y,a,b,1,r);round(x+1,y+1,a-2,b-2,c,Math.max(1,r-1));
  }
  function sparkle(x,y,c){box(x-2,y,5,1,c);box(x,y-2,1,5,c);box(x,y,1,1,2)}
  
  const pip=name==='pip',cat=name==='miso',ghost=name==='echo',frog=name==='fig',bot=name==='byte',oct=name==='dot';
  const col=pip?9:cat?3:ghost?20:frog?14:bot?10:24;
  const shade=pip?8:cat?16:ghost?19:frog?13:bot?9:25;
  const jump=[0,1,3,5,6,6,5,3,1,0,0,0][f]||0, y=12-jump;
  const blink=f===13;
  const wave=f===3||f===4||f===7||f===8;
  round(11+jump,43,26-jump*2,2,8,1);
  if(pip||cat){
    blob(2,y+13,10,13,col,4);blob(4,y+19,14,10,col,4);
    box(5,y+19,6,6,col);box(3,y+16,8,3,pip?7:16);
    box(6,y+23,3,4,pip?7:16);box(5,y+14,4,1,2);
  }
  if(!ghost&&!oct) for(const x of [14,26]) blob(x,y+24,9,7,shade);
  if(oct||ghost) for(let i=0;i<4;i++)blob(8+i*8,y+21+(i%2===+wave?1:3),8,7,shade);
  blob(12,y+12,24,17,shade,6);
  round(15,y+15,18,12,col,4);
  if(pip||cat) {
    for(const x of [9,28]){
      blob(x,y-4,11,12,shade,cat?2:4);round(x+3,y-1,5,6,7,2);box(x+4,y,3,3,11);
    }
  }
  if(bot){box(23,y-4,2,7,1);blob(21,y-5,6,6,5,2);box(23,y-4,2,2,3)}
  blob(8,y,32,21,shade,7);round(10,y+1,28,17,col,6);
  box(16,y+1,13,1,2);box(13,y+2,4,1,2);
  if(pip){
    round(10,y+8,28,10,2,4);
    for(const x of [10,25])round(x,y+7,13,9,7,4);
    box(22,y+9,4,5,7);round(19,y+13,10,5,2,2);
    blob(12,y+19,24,5,5,2);box(16,y+20,14,1,4);
  }
  if(cat){
    for(const x of [19,23,27])box(x,y+1,2,4,16);
    round(16,y+12,16,7,2,3);
  }
  if(frog){
    for(const x of [10,27]){blob(x,y-2,11,11,14,5);round(x+2,y,7,8,2,3)}
    round(11,y+13,26,6,2,3);
  }
  if(ghost||bot){
    if(bot)round(11,y+4,26,13,1,4);
    if(ghost){round(9,y-3,30,14,1,6);round(11,y-1,26,15,18,6);round(12,y+1,24,17,col,5)}
    for(const x of [5,36]){blob(x,y+6,7,10,bot?21:18,2);box(x+2,y+8,3,5,bot?22:19)}
  }
  if(oct) {blob(26,y-4,10,7,5,2);blob(34,y-4,8,7,5,2);blob(31,y-2,6,5,3,1)}
  // Every outfit has an independent three-tone fabric palette.
  if(outfit==='courier'){
    blob(12,y-5,19,9,27,4);box(15,y-4,12,2,28);blob(18,y,17,4,29,2);
    box(21,y-3,4,3,3);box(22,y-2,2,2,16);
  }else if(outfit==='royal'){
    blob(15,y-2,18,6,16,1);
    for(const x of [15,22,29]){blob(x,y-5,4,6,3,1);box(x+1,y-1,2,3,3)}
    box(16,y,16,2,3);box(22,y-1,4,4,27);box(23,y,2,1,28);
  }else if(outfit==='beanie'){
    blob(10,y-4,28,10,27,5);blob(20,y-6,7,5,28,2);
    for(let i=14;i<37;i+=4)box(i,y-1,1,5,29);
    blob(9,y+2,30,5,28,2);box(27,y+3,5,3,2);
  }else if(outfit==='pilot'){
    blob(7,y,34,6,29,2);
    for(const x of [11,25]){
      blob(x,y-2,12,10,27,3);round(x+2,y,8,6,10,2);
      box(x+4,y+1,5,3,21);box(x+3,y+1,2,2,2);
    }
  }else if(outfit==='bloom'){
    for(const x of [13,20,27]){round(x,y-2,8,6,12,2);round(x+1,y-1,6,3,13,1)}
    for(const x of [15,22,29]){round(x,y-3,5,9,27,2);round(x-2,y-1,9,5,28,2);box(x+1,y,3,3,3)}
  }
  if(outfit==='formal'){
    for(const x of [10,25]){blob(x,y+7,13,8,29,2);round(x+2,y+8,9,5,1,1);box(x+3,y+8,4,1,28)}
    box(22,y+9,4,2,1);
  }
  blob(10,y+18,28,9,27,3);box(12,y+19,23,1,28);
  if(outfit==='formal'){
    for(const x of [17,25])blob(x,y+16,7,6,27,1);
    box(22,y+17,5,4,29);
  }else{
    blob(2,y+17,15,5,27,2);box(4,y+18,9,1,28);
    blob(7,y+21,10,5,29,2);
  }
  const ey=y+(frog?(outfit==='pilot'||outfit==='formal'?9:outfit==='beanie'||outfit==='bloom'?5:3):9);
  for (const x of [15,30]){
    const c=bot?22:1;
    if(blink) box(x,ey+2,4,1,c);
    else {round(x,ey,4,5,c,1);box(x+1,ey,2,2,2)}
    if(!frog&&!bot)box(x===15?12:33,y+13,3,2,11);
    if(frog)box(x===15?11:33,y+10,4,2,11);
  }
  const mouth=y+(frog&&ey<y+9?11:14);
  box(22,mouth,5,2,bot?22:1);
  if(!pip){box(21,mouth-1,1,2,1);box(27,mouth-1,1,2,1)}
  if(pip)box(23,mouth+2,3,1,1);
  if(cat||bot){
    blob(14,y+20,22,10,8,2);box(16,y+21,18,1,9);
    box(12,y+29,26,2,1);box(14,y+29,22,1,10);
    if(cat) for(let i=0;i<3;i++) box(20+i*4,y+26-i*2,3,2+i*2,[22,3,5][i]);
    else for(let i=0;i<3;i++){box(19+i,y+25-i,2,1,2);box(19+i,y+25+i,2,1,2);box(28-i,y+25-i,2,1,2);box(28-i,y+25+i,2,1,2)}
  }else if(ghost){
    blob(15,y+20,18,9,2,2);box(18,y+28,3,2,1);
    for(const x of [19,23,27])box(x,y+23,2,2,18);
  }else if(frog||oct){
    blob(15,y+19,18,12,2,2);
    if(frog){
      box(16,y+20,16,3,5);
      for(const x of [19,24,29]){box(x,y+18,1,4,1);box(x-1,y+24,2,2,8);box(x-1,y+27,2,2,8)}
    }else{
      box(20,y+18,8,3,8);
      for(const j of [22,26]){box(18,y+j,3,3,13);box(22,y+j+1,8,1,7)}
    }
  }else{
    blob(14,y+21,21,10,2,1);
    for(let i=0;i<5;i++){box(15+i*2,y+22+i,2,1,8);box(32-i*2,y+22+i,2,1,8)}
    box(20,y+24,9,6,23);
    for(let i=0;i<3;i++)box(21+i,y+26+i,2,1,2);
    for(let i=0;i<4;i++)box(24+i,y+28-i,1,1,2);
  }
  blob(10,y+21,7,6,col,2);
  if(wave||ghost) {blob(34,y+16,8,9,col,3);box(38,y+15,2,3,1)}
  else blob(32,y+21,7,6,col,2);
  // Taskuary's six spokes on a slate enamel pin.
  round(32,y+20,9,9,1,3);round(33,y+21,7,7,7,2);
  box(36,y+21,1,7,2);
  for(const x of [34,38]) for(const j of [22,25])box(x,y+j,1,2,2);
  box(35,y+23,3,3,2);box(36,y+24,1,1,7);
  if(f<10){sparkle(5,y+6,16);sparkle(43,y+1,3);}
  if(jump>2){box(10,y+31,2,2,5); box(38,y+30,2,2,22)}
  const data=new Uint8Array(w*w);
  for(let j=0;j<w;j++)for(let i=0;i<w;i++)data[j*w+i]=pixels[Math.floor(j/scale)*size+Math.floor(i/scale)];
  return data;
}

// GIF89a with one shared 32-entry color table. Store the dictionary as
// (prefix code, next color) -> extended code. Index zero means no entry.
function gifData(frame, dictionary) {
  const bytes = [];
  let bits=0, pending=0, width=6, next=34;
  function emit(code) {
    pending |= code << bits;
    bits += width;
    while(bits>=8) {
      bytes.push(pending & 255);
      pending >>>= 8;
      bits -= 8;
    }
  }
  dictionary.fill(0);
  emit(32); // clear
  let prefix=frame[0];
  for(let i=1;i<frame.length;i++) {
    const pixel=frame[i], key=prefix*32+pixel;
    if(dictionary[key]) {
      prefix=dictionary[key];
      continue;
    }
    emit(prefix);
    // The decoder builds its dictionary one emitted code behind the encoder.
    if(next===(1<<width) && width<12) width++;
    if(next<4096) dictionary[key]=next++;
    else {
      emit(32);
      dictionary.fill(0);
      width=6; next=34;
    }
    prefix=pixel;
  }
  emit(prefix);
  if(next===(1<<width) && width<12) width++;
  emit(33); // end
  if(bits) bytes.push(pending);
  return bytes;
}

function animation(pet, look, palette) {
  const out=[71,73,70,56,57,97,w,0,w,0,0xf4,0,0,...palette];
  while(out.length<13+32*3) out.push(0);
  out.push(33,255,11,...new TextEncoder().encode('NETSCAPE2.0'),3,1,0,0,0);
  const dictionary=new Uint16Array(4096*32);
  // Identical poses in the old 16-frame loop share their timing.
  for(const [pose,delay] of [[0,100],[1,9],[2,9],[3,9],[4,9],[5,9],[6,9],[7,9],[8,9],[9,9],[10,27],[13,9],[14,144]]) {
    const bytes=gifData(draw(pet,look,pose),dictionary);
    out.push(33,249,4,9,delay,0,0,0,44,0,0,0,0,w,0,w,0,0,5);
    for(let i=0;i<bytes.length;i+=255) {
      const block=bytes.slice(i,i+255);
      out.push(block.length,...block);
    }
    out.push(0);
  }
  return Uint8Array.from([...out,59]);
}

const bigEndian = n => [n>>>24,(n>>>16)&255,(n>>>8)&255,n&255];
function chunk(type, data) {
  const contents=[...new TextEncoder().encode(type),...data];
  let crc=-1;
  for(const byte of contents) {
    crc ^= byte;
    for(let i=0;i<8;i++) crc=(crc>>>1)^((crc&1)?0xedb88320:0);
  }
  return [...bigEndian(data.length),...contents,...bigEndian(~crc)];
}

// Indexed PNG. The first byte of each row is the zero filter.
async function still(frame,palette) {
  const rows=new Uint8Array((w+1)*w);
  for(let y=0;y<w;y++) rows.set(frame.subarray(y*w,(y+1)*w),y*(w+1)+1);
  const stream=new Response(rows).body.pipeThrough(new CompressionStream('deflate'));
  const compressed=new Uint8Array(await new Response(stream).arrayBuffer());
  return Uint8Array.from([137,80,78,71,13,10,26,10,
    ...chunk('IHDR',[...bigEndian(w),...bigEndian(w),8,3,0,0,0]),
    ...chunk('PLTE',palette),...chunk('tRNS',[0]),...chunk('IDAT',compressed),...chunk('IEND',[])]);
}

export function parseMascot(path) {
  const match=/^([a-z]+)\/([a-z]+)-([a-z]+)\.(png|gif)$/.exec(path);
  if(!match) return null;
  const [,pet,look,tone,format]=match;
  if(!Object.hasOwn(crew,pet)||!outfits.includes(look)||!Object.hasOwn(themes,tone)) return null;
  return {pet,look,tone,format};
}

export async function renderMascot(path) {
  const spec=parseMascot(path);
  if(!spec) throw new Error('Unknown mascot');
  const {pet,look,tone,format}=spec;
  const palette=basePalette.concat(themes[tone]).flatMap(s=>s.match(/../g).map(c=>parseInt(c,16)));
  const bytes=format==='gif'?animation(pet,look,palette):await still(draw(pet,look,0),palette);
  return new Blob([bytes],{type:'image/'+format});
}
