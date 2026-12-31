// Run against a local static site. Keep all clipboard writes inside the test tab.
import assert from 'node:assert/strict';
import { parseMascot } from '../../site/email/mascots.js';
import puppeteer from 'puppeteer-core';
const browser = await puppeteer.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try {
  const page=await browser.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.evaluateOnNewDocument(()=>{
    Object.defineProperty(navigator,'clipboard',{value:{
      write:async ([item])=>{window.copied=await (await item.getType('text/html')).text()},
      writeText:async url=>{window.shared=url}
    }});
    URL.createObjectURL=blob=>{window.downloaded=blob.text();return '#'};
    HTMLAnchorElement.prototype.click=()=>{};
  });
  const url=process.argv[2] || 'http://127.0.0.1:5291/email/';
  await page.goto(url);
  const files=await page.evaluate(()=>{
    const keys=id=>[...document.querySelectorAll('#'+id+' button')].map(b=>b.dataset.option);
    return keys('pets').flatMap(p=>keys('looks').flatMap(l=>keys('colors').flatMap(t=>['gif','png'].map(ext=>p+'/'+l+'-'+t+'.'+ext))));
  });
  assert.equal(new Set(files).size,432);
  assert.ok(files.every(parseMascot));
  await page.click('[data-option=pilot]');
  await page.click('[data-option=rose]');
  await page.click('[data-option=echo]');
  await page.type('#name','Indigo & <team>');
  await page.type('#web','example.com');
  await page.type('#mail','test@example.org');
  await page.click('#copy');
  await page.waitForFunction(()=>window.copied);
  const html=await page.evaluate(()=>window.copied);
  assert.match(html,/data:image\/gif;base64/);
  assert.match(html,/Indigo &amp; &lt;team&gt;/);
  assert.match(html,/href="https:\/\/example.com\//);
  assert.match(html,/mailto:test@example.org/);
  await page.click('#share');
  const shared=await page.evaluate(()=>window.shared);
  assert.equal(shared,'https://taskuary.com/email/?pet=echo&look=pilot&tone=rose&for=agent');
  await page.click('#human');
  assert.equal(await page.$eval('#name',e=>e.value),'');
  await page.type('#name','Sam');
  await page.click('#motion');
  await page.click('#stacked');
  await page.click('#credit');
  await page.click('#html');
  await page.waitForFunction(()=>window.downloaded);
  const file=await page.evaluate(()=>window.downloaded);
  assert.match(file,/data:image\/png;base64/);
  assert.doesNotMatch(file,/taskuary.com|Indigo/);
  for(const width of [320,375,768,1280]){
    await page.setViewport({width,height:840});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
  }
  await page.goto(url+new URL(shared).search);
  await page.waitForSelector('#signature img');
  assert.equal(await page.$eval('#image',a=>a.download),'taskuary-echo-pilot-rose.gif');
  assert.match(await page.$eval('#signature img',img=>img.src),/^data:image\/gif;base64,/);
  await page.evaluate(async()=>Promise.all([...document.images].map(img=>img.decode())));
  assert.deepEqual(errors,[]);
  console.log('Signature maker checks passed.');
}finally{await browser.close()}
