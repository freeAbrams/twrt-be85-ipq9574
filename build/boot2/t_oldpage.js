// The first recovery page (uIP) of a unit with firmware 20261227 or older, used by an ordinary browser; started by t_oldpage.py
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(), p = await b.newPage(); await p.goto('http://192.168.0.1/');
  const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#submit-file')]); await fc.setFiles('/pkg.itb'); await p.waitForTimeout(1500); await p.click('#submit-btn');
  await p.waitForURL(/result\.html/, { timeout: 60000 }); console.log((await p.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ')); await b.close();
})().catch(e => { console.log('ERR', e); process.exit(1); });
