// Capture the social card from the same art and fonts as the signature maker.
// Run from website with the static site served on localhost.
import puppeteer from 'puppeteer-core';
import { fileURLToPath } from 'node:url';
const browser = await puppeteer.launch({executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try {
  const page = await browser.newPage();
  await page.setViewport({width:1200,height:630});
  await page.goto(process.argv[2] || 'http://127.0.0.1:5291/email/');
  await page.addStyleTag({content:`
    body{min-height:100vh;background:linear-gradient(125deg,#e7e3ff,#c5c8ff 58%,#a7dcff);text-align:center}
    header,.studio,details,footer,.wardrobe,.picker .row,#heroPet,.hero:before,#pets button:after{display:none}
    .hero{display:block;background:none;margin:0;padding:78px 0 12px}
    h1{font-size:110px;margin:22px 0 12px}
    .eyebrow{font-size:22px}
    .hero p:last-child{font-size:31px}
    .picker{padding-top:24px}
    #pets button,#pets button[aria-pressed=true]{flex-direction:column;background:none;border:0;box-shadow:none;height:210px;font-size:24px}
    #pets small{display:none}
    #pets img{width:156px}
    #pets{gap:4px}
    .strip{height:12px;background:#837ac6;position:absolute;bottom:0;width:100%}
  `});
  await page.waitForFunction(()=>document.querySelector('#signature img') && [...document.images].every(img=>img.src));
  await page.evaluate(async()=>{
    document.body.insertAdjacentHTML('beforeend','<div class="strip"></div>');
    await Promise.all([...document.images].map(i=>i.decode()));
  });
  await page.screenshot({path:fileURLToPath(new URL('../../site/email/share.png',import.meta.url))});
} finally {await browser.close()}
