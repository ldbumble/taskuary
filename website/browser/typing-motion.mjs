// Record a clean fixture, never the user's app. Run with ffmpeg on PATH.
import puppeteer from 'puppeteer-core';
import {record} from './recorder.mjs';
import path from 'node:path';
import {writeFile, mkdir} from 'node:fs/promises';
const [out,base='http://127.0.0.1:5288/',...cases]=process.argv.slice(2);
if(!cases.length)cases.push('long','short','history','teams','code','report','advisor','mobile','new','send','signature','signature-mobile','signature-stacked');
if(!out)throw Error('Supply a new output directory');
await mkdir(out,{recursive:false});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const browser=await puppeteer.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
const notes=[];
async function run(name){
 const p=await browser.newPage(),phone=name.includes('mobile'),email=name.startsWith('signature');
 try{
 await p.setViewport({width:phone?390:1366,height:phone?844:768,isMobile:phone,deviceScaleFactor:1});
 p.on('pageerror',e=>console.log(name,e.message));
 await p.goto(email?'http://127.0.0.1:5291/email/':base);
 await sleep(1500);
 const pick=async text=>{
   await p.evaluate(s=>{const e=[...document.querySelectorAll('[data-tq-key],button')].find(b=>b.offsetWidth&&b.innerText.includes(s));
    if(!e)throw Error('Missing '+s);(e.querySelector('.card')||e).click()},text);
   await sleep(900);
 };
 if(name==='short')await pick('Invoice 88213');
 if(name==='report')await pick('Vendor spend, weekly');
 if(name==='advisor')await pick('Protect $540');
 if(name==='teams')await pick('Vendor spend as');
 if(name==='code')await pick('Fix the overnight');
 if(name==='new')await pick('New');
 if(name.includes('stacked'))await p.click('#stacked');
 const selector=email?'#name':'textarea.tq-grow';
 const input=await p.waitForSelector(selector,{visible:true,timeout:4000});
 await input.focus();
 // Start with the field on screen. Chrome reveals an off-screen caret on first input.
 if(email)await input.evaluate(e=>e.scrollIntoView({block:'start'}));
 if(name==='history')await p.evaluate(()=>{const v=document.querySelector('.tq-aui-viewport');v.scrollTop-=660});
 await sleep(400);
 const dir=path.join(out,name);
 const rec=await record(p,dir,{fps:60});
 await input.evaluate(e=>{
   const v=document.querySelector('.tq-aui-viewport');
   const marker=document.querySelector('#copy')||v?.querySelector('[data-tq-review-card]')||v?.lastElementChild;
   const start=performance.now();
   window.samples=[];
   window.phase='idle';
   function frame(){
    const r=e.getBoundingClientRect();
    window.samples.push({ms:Math.round(performance.now()-start),phase:window.phase,length:e.value.length,
     bottom:r.bottom, height:r.height, internal:e.scrollTop, max:e.scrollHeight-e.clientHeight,
     page:scrollY, chat:v?.scrollTop, gap:v&&v.scrollHeight-v.clientHeight-v.scrollTop,
     marker:marker?.getBoundingClientRect().bottom, view:v?.clientHeight});
    if(window.phase!=='end')requestAnimationFrame(frame);
   }
   frame();
 });
 const phase=async s=>{await sleep(160);await p.evaluate(s=>window.phase=s,s)};
 const type=s=>p.keyboard.type(s,{delay:26});
 const insert=s=>p.keyboard.sendCharacter(s);
 await phase('short'); await type(email?'Sam Peters':'Check my draft');
 if(email){
   for(const [id,text] of [['role','Office assistant'],['org','Acme'],['web','example.org'],['mail','customer-care@example.org'],['phone','1-800-555-0100']]){
    await phase(id);await p.$eval('#'+id,e=>e.focus({preventScroll:true}));await type(text)
   }
 }else{
   await phase('wrap'); await insert(' and confirm which receipts are still missing from the monthly report. '.repeat(3)); await type('Look at these.');
   await phase('newline');await p.keyboard.down('Shift');await p.keyboard.press('Enter');await p.keyboard.up('Shift');await type('Thanks!');
   await phase('paste');await insert(Array.from({length:12},(_,i)=>'\nReceipt '+(i+1)).join(''));
   await phase('capped');await type(' needs another check.');
   await phase('middle');await input.evaluate(e=>{e.setSelectionRange(4,4);e.scrollTop=0});await type(' this');
   await phase('delete');await p.keyboard.down('Control');await p.keyboard.press('a');await p.keyboard.up('Control');await p.keyboard.press('Backspace');
   await phase('retype');await type('What is outstanding?');
   if(name==='send'){await phase('submit');await p.keyboard.press('Enter');await sleep(2500)}
 }
 await phase('end');
 const samples=await p.evaluate(()=>window.samples);
 const frames=await rec.stop({sheet:0});
 await writeFile(path.join(dir,'motion.json'),JSON.stringify(samples));
 const summary=Object.fromEntries([...new Set(samples.map(x=>x.phase))].map(phase=>{
   const rows=samples.filter(x=>x.phase===phase);
   return [phase,Object.fromEntries(['bottom','height','internal','page','chat','gap','marker'].map(k=>[k,[...new Set(rows.map(x=>Math.round(x[k])))].slice(0,9).join('/')]))]
 }));
 const editing=samples.filter(s=>!['submit','end'].includes(s.phase));
 const moved=['bottom','height','page','chat','marker'].filter(k=>{
   const values=editing.map(s=>s[k]).filter(Number.isFinite);
   return Math.max(...values)-Math.min(...values)>1;
 });
 if(moved.length||frames.length<2||!editing.some(s=>s.length>0)) {
   console.error(name,'unexpected movement or incomplete recording',moved);
   process.exitCode=1;
 }
 console.log(name,frames.length,'frames',editing.length,'measurements');
 notes.push({name,summary});
 }finally{await p.close()}
}
try{
 for(const name of cases)try{await run(name)}catch(e){console.error(name,e.message);process.exitCode=1}
 await writeFile(path.join(out,'summary.json'),JSON.stringify(notes,null,2));
}finally{await browser.close()}
