import { crew, outfits, colors, renderMascot } from './mascots.js';
const $ = id => document.getElementById(id);
const linkBase = 'https://taskuary.com/email/';
const params = new URLSearchParams(location.search);
const option = (key,allowed,fallback) => allowed.includes(params.get(key)) ? params.get(key) : fallback;
let pet = option('pet',Object.keys(crew),'pip');
let look = option('look',outfits,crew[pet][3]);
let tone = option('tone',Object.keys(colors),crew[pet][4]);
let keepLook = params.has('look'), keepTone = params.has('tone');
let isAgent = params.get('for')!=='me';
const fields = [...document.querySelectorAll('#fields input')];
const drafts = [{},{}];
const cap = s => s[0].toUpperCase()+s.slice(1);
const file = () => pet+'/'+look+'-'+tone+($('motion').checked?'.gif':'.png');
const shareURL = () => linkBase+'?'+new URLSearchParams({pet,look,tone,for:isAgent?'agent':'me'});
const escapeHTML = s => s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
// Count use into the site's own stats (functions/api/ev.js, the homepage's session id): which button and which
// mascot, never a word typed here. Copies of the page elsewhere count nothing.
const counted=/(^|\.)taskuary\.com$/.test(location.hostname);
const session=(()=>{
  try{
    let s=sessionStorage.getItem('tq_demo_sid');
    if(!s)sessionStorage.setItem('tq_demo_sid',s=Math.random().toString(36).slice(2)+Date.now().toString(36));
    return s;
  }catch{return 'nostore'}
})();
function count(kind,...what){
  if(!counted)return;
  const body=JSON.stringify({sid:session,page:location.pathname,ref:document.referrer.split('/').slice(0,3).join('/'),
    mobile:matchMedia('(max-width: 900px)').matches,events:what.map(w=>({kind,what:w}))});
  try{navigator.sendBeacon('/api/ev',new Blob([body],{type:'application/json'}))}catch{}
}
const took=how=>count('sig','took',how,'pet:'+pet,'for:'+(isAgent?'agent':'me'));
count('open','signatures');
if(params.has('pet'))count('sig','from-link');
let timeout;
function notify(text) {
  clearTimeout(timeout);
  $('status').textContent=text;
  timeout=setTimeout(()=>$('status').textContent='',4200);
}
function addChoice(group,id,content,onClick) {
  const btn=document.createElement('button');
  btn.dataset.option=id;
  btn.innerHTML=content;
  btn.addEventListener('click',()=>{onClick();render()});
  $(group).append(btn);
  return btn;
}
// Only render the designs this visitor sees. Reuse the current image while
// editing text and keep a few recently visited options for hover and undo.
const previews=new Map();
function preview(path) {
  if(!previews.has(path)){
    if(previews.size>=16)previews.delete(previews.keys().next().value);
    const promise=renderMascot(path).then(blob=>new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result);
      reader.onerror=reject;
      reader.readAsDataURL(blob);
    }));
    previews.set(path,promise);
  }
  return previews.get(path);
}
for(const [key,[name,job,,hat,color]] of Object.entries(crew)){
  const src=key+'/'+hat+'-'+color;
  const button=addChoice('pets',key,'<img alt=""><span>'+name+'<small>'+job+'</small></span>',()=>{
    pet=key;
    if(!keepLook) look=hat;
    if(!keepTone) tone=color;
  });
  const show=async animated=>{
    const path=src+(animated?'.gif':'.png');
    button.dataset.preview=path;
    const data=await preview(path);
    if(button.dataset.preview===path)button.firstChild.src=data;
  };
  show(false);
  button.onmouseenter=()=>show($('motion').checked);
  button.onmouseleave=()=>show(false);
}
for(const item of outfits) addChoice('looks',item,cap(item),()=>{look=item;keepLook=true});
for(const [key,hex] of Object.entries(colors)){
  const button=addChoice('colors',key,'',()=>{tone=key;keepTone=true});
  button.style.setProperty('--swatch',hex);
  button.title=cap(key);
  button.setAttribute('aria-label',cap(key));
}
function switchMode(agent) {
  for(const field of fields) drafts[+isAgent][field.id]=field.value;
  isAgent=agent;
  for(const field of fields) field.value=drafts[+isAgent][field.id]||'';
  render();
}
$('human').onclick=()=>switchMode(false);
$('agent').onclick=()=>switchMode(true);
$('motion').checked=!matchMedia('(prefers-reduced-motion: reduce)').matches;
$('shuffle').onclick=()=>{
  const random=values=>values[Math.floor(Math.random()*values.length)];
  pet=random(Object.keys(crew).filter(p=>p!==pet));
  look=random(outfits);
  tone=random(Object.keys(colors));
  keepLook=keepTone=true;
  render();
};
function website(raw){
  if(!raw)return null;
  try{
    const u=new URL(/^https?:\/\//i.test(raw)?raw:'https://'+raw);
    if(['https:','http:'].includes(u.protocol)&&u.hostname.includes('.')&&!u.username&&!u.password)return u;
  }catch{}
  return null;
}
function signature(src) {
  const get=id=>$(id).value.trim();
  const [moniker,,job]=crew[pet];
  const name=get('name')||(isAgent?moniker:'Your name');
  const role=get('role')||(isAgent?job:'');
  const org=get('org'), mail=get('mail'), phone=get('phone'), url=website(get('web'));
  const accent=colors[tone], stack=$('stacked').checked;
  const font='font-family:Arial,Helvetica,sans-serif;';
  const anchor=(dest,text,color)=>'<a style="text-decoration:none;color:'+color+';" href="'+escapeHTML(dest)+'">'+escapeHTML(text)+'</a>';
  const separator=' &nbsp;·&nbsp; ';
  const emailOK=mail&&$('mail').validity.valid;
  const tel=phone.replace(/[^+0-9]/g,'');
  const contacts=[emailOK&&anchor('mailto:'+mail,mail,'#474960'),tel&&anchor('tel:'+tel,phone,'#474960')].filter(Boolean);
  const subtitle=[role,org].filter(Boolean).join(' · ');
  const badge=isAgent?'<span style="font-size:10px;letter-spacing:1px;color:'+accent+';"> &nbsp; AGENT</span>':'';
  const portrait='<img src="'+escapeHTML(src)+'" alt="'+moniker+'" width="84" height="84" style="display:block;width:84px;height:84px;border:0;">';
  const lines=[
    '<div style="font-size:21px;font-weight:700;line-height:26px;color:#23233c;">'+escapeHTML(name)+badge+'</div>',
    subtitle&&'<div style="font-weight:bold;color:'+accent+';">'+escapeHTML(subtitle)+'</div>',
    contacts.length?'<div>'+contacts.join(separator)+'</div>':'',
    url&&'<div>'+anchor(url.href,url.hostname.replace(/^www\./,''),accent)+'</div>',
    $('credit').checked?'<div style="padding-top:5px;font-size:11px;">'+anchor(shareURL(),isAgent?'Powered by Taskuary':moniker+' · Made with Taskuary',accent)+'</div>':''
  ].filter(Boolean).join('');
  const border=stack?'border-top:2px solid '+accent+';padding-top:9px;':'border-left:2px solid '+accent+';padding-left:15px;';
  const html='<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;max-width:100%;'+font+'"><tbody><tr><td valign="middle" style="padding:0 12px 0 0;">'+portrait+'</td>'+(stack?'</tr><tr>':'')+
    '<td valign="middle" style="'+font+border+'font-size:13px;line-height:19px;color:#474960;overflow-wrap:anywhere;word-break:break-word;">'+lines+'</td></tr></tbody></table>';
  const plain=[name+(isAgent?' (agent)':''),subtitle,emailOK&&mail,tel&&phone,url?.href,$('credit').checked&&shareURL()].filter(Boolean).join('\n');
  return {html,plain};
}
async function render(){
  for(const [group,key] of Object.entries({pets:pet,looks:look,colors:tone})){
    for(const btn of $(group).children)btn.setAttribute('aria-pressed',String(btn.dataset.option===key));
  }
  $('human').setAttribute('aria-pressed',String(!isAgent));
  $('agent').setAttribute('aria-pressed',String(isAgent));
  $('nameLabel').textContent=isAgent?'Agent name':'Your name';
  $('roleLabel').textContent=isAgent?'Specialty':'Job title';
  $('name').placeholder=isAgent?crew[pet][0]:'Alex Morgan';
  $('role').placeholder=isAgent?crew[pet][2]:'Product designer';
  $('mail').placeholder=isAgent?'agent@example.com':'alex@example.com';
  $('web').setCustomValidity($('web').value&&!website($('web').value.trim())?'Enter a website such as example.com':'');
  const src=file();
  const data=await preview(src);
  if(src!==file())return;
  if($('heroPet').src!==data)$('heroPet').src=data;
  $('image').href=data;
  $('image').download='taskuary-'+src.replace('/','-');
  $('image').textContent=$('motion').checked?'Save GIF':'Save PNG';
  const previewBox=$('signature');
  const stacked=$('stacked').checked;
  // Keep the existing animation and layout while editing the text column.
  const template=document.createElement('template');
  template.innerHTML=signature(data).html;
  const table=template.content.firstElementChild;
  if(previewBox.firstElementChild && previewBox.classList.contains('stacked')===stacked){
    const portrait=previewBox.querySelector('img');
    if(portrait.src!==data)portrait.src=data;
    portrait.alt=crew[pet][0];
    previewBox.querySelector('tr:last-child td:last-child').replaceWith(table.querySelector('tr:last-child td:last-child'));
  }else{
    previewBox.classList.toggle('stacked',stacked);
    previewBox.replaceChildren(table);
  }
}
$('fields').oninput=render;
for(const id of ['credit','stacked','motion'])$(id).onchange=render;
render();

// A production paste references the public image. Offline HTML and local
// previews embed the bytes instead, so test signatures never point to localhost.
async function portable() {
  const src=file(), result=signature(src);
  const data=await preview(src);
  result.html=result.html.replace('src="'+src+'"','src="'+data+'"');
  return result;
}
function valid(){
  if(!isAgent&&!$('name').value.trim()){
    $('name').focus(); notify('Enter your name to finish the signature.'); return false;
  }
  return fields.every(input=>input.reportValidity());
}
// Manual copy in a hosted email editor should use the same permanent URL.
document.addEventListener('copy',event=>{
  const selection=getSelection();
  if(!event.clipboardData||!selection?.rangeCount||selection.isCollapsed||
     !$('signature').contains(selection.getRangeAt(0).commonAncestorContainer))return;
  const content=signature(location.origin==='https://taskuary.com'?linkBase+file():$('image').href);
  event.clipboardData.setData('text/html',content.html);
  event.clipboardData.setData('text/plain',content.plain);
  event.preventDefault();
  took('copy');
});
function selectSignature(){
  const range=document.createRange(),selection=getSelection();
  range.selectNodeContents($('signature'));
  selection.removeAllRanges();selection.addRange(range);
  notify('Signature selected. Press Ctrl+C or ⌘C to copy.');
}
$('select').onclick=selectSignature;
$('copy').onclick=async()=>{
  if(!valid())return;
  try{
    if(!navigator.clipboard?.write||!window.ClipboardItem)return selectSignature();
    const content=location.origin==='https://taskuary.com'?Promise.resolve(signature(linkBase+file())):portable();
    const part=(key,type)=>content.then(s=>new Blob([s[key]],{type}));
    await navigator.clipboard.write([new ClipboardItem({'text/html':part('html','text/html'),'text/plain':part('plain','text/plain')})]);
    notify('Signature copied! Paste into your email settings.');
    took('copy');
  }catch{selectSignature()}
};
$('html').onclick=async()=>{
  if(!valid())return;
  try{
    const {html}=await portable();
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob(['<!doctype html><html lang="en"><meta charset="utf-8"><title>Email signature</title><body>'+html+'</body></html>'],{type:'text/html'}));
    a.download='taskuary-signature.html';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
    took('html');
  }catch{notify('Could not load the mascot. Check your connection and retry.')}
};
$('image').onclick=()=>took('image');
$('share').onclick=async()=>{
  count('sig','share');
  const url=shareURL();
  try{
    await navigator.clipboard.writeText(url);
    notify('Maker link copied with your mascot and outfit. No personal details.');
  }catch{window.prompt('Copy your mascot link',url)}
};
