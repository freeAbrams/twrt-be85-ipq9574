// Recovery page in a real browser; started by t_browser.py inside the network namespace of the emulated unit
const { chromium, devices } = require('playwright'), fs = require('fs');
const ok = (n, c, x = '') => console.log((c ? 'PASS ' : 'FAIL ') + n, x), U = 'http://192.168.0.1/';
(async () => {
  const b = await chromium.launch(), errs = [];
  const watch = p => { p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type() == 'error' && errs.push(m.text())); p.on('dialog', d => d.accept()); };
  const c = await b.newContext({ locale: 'zh-CN', viewport: { width: 1100, height: 760 }, deviceScaleFactor: 2, acceptDownloads: true }), p = await c.newPage(); watch(p);
  await p.goto(U); await p.waitForSelector('#net.on'); ok('page opens in Chinese', (await p.textContent('h2')) == '更新固件'); await p.screenshot({ path: '/o/web-update.png' });
  await p.setInputFiles('#file', { name: 'be85-v2-1.3.0.bin', mimeType: 'application/octet-stream', buffer: Buffer.alloc(3e6, 7) }); await p.waitForSelector('#result .bad'); ok('foreign file is refused before the upload', (await p.textContent('#result')).includes('不是 BE85 的更新包'));
  await p.setInputFiles('#file', '/i/bad-bitflip.itb'); await p.waitForSelector('#result .bad pre', { timeout: 60000 }); const bad = await p.textContent('#result'); ok('damaged package', bad.includes('检查没有通过') && bad.includes('sha256'), bad.slice(0, 200)); await p.screenshot({ path: '/o/web-bad.png' });
  // device
  await p.click('nav button[data-p=device]'); await p.click('#read'); await p.waitForSelector('#info table'); const inf = await p.textContent('#info'); ok('device page', inf.includes('分区槽 1: OpenWrt') && inf.includes('原厂固件') && (await p.textContent('#ports')).includes('10 Gbit/s'), inf.slice(0, 120)); await p.screenshot({ path: '/o/web-device.png', fullPage: true });
  // backup
  await p.click('nav button[data-p=backup]'); await p.waitForSelector('#parts tr:nth-child(5)'); await p.screenshot({ path: '/o/web-backup.png' });
  const [d] = await Promise.all([p.waitForEvent('download'), p.click('#parts tr:has(code:text-is("0:ART")) a >> nth=0')]); const f = await d.path(); ok('download', d.suggestedFilename() == 'be85-0_ART.bin' && fs.statSync(f).size > 100000, d.suggestedFilename() + ' ' + fs.statSync(f).size);
  // terminal
  await p.click('nav button[data-p=term]'); await p.fill('#cmd', 'be85 status'); await p.press('#cmd', 'Enter'); await p.waitForFunction(() => document.querySelector('#log').textContent.includes('usable system'), null, { timeout: 15000 }); await p.waitForTimeout(800); await p.screenshot({ path: '/o/web-term.png' }); const l = await p.textContent('#log'); ok('terminal', l.includes('be85-boot2# be85 status') && l.split('usable system').length == 2);
  // phone, English, dark
  const m = await b.newContext({ ...devices['iPhone 14'], locale: 'en-US', colorScheme: 'dark' }), q = await m.newPage(); watch(q); await q.goto(U); await q.waitForSelector('#net.on'); ok('English on a phone, no sideways scrolling', (await q.textContent('h2')) == 'Update firmware' && await q.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await q.screenshot({ path: '/o/web-phone.png' });
  await q.click('nav button[data-p=backup]'); await q.waitForSelector('#parts tr:nth-child(5)'); ok('backup page on a phone', await q.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await q.screenshot({ path: '/o/web-phone-backup.png' }); await m.close();
  // the real thing
  await p.click('nav button[data-p=update]'); await p.setInputFiles('#file', '/i/fw-plain.itb'); await p.waitForSelector('#result button', { timeout: 60000 }); const pl = await p.textContent('#result'); ok('package without uboot2', pl.includes('PLAIN') && !/null|undefined|uboot2/.test(pl), pl.slice(0, 120)); await p.click('#result button >> nth=1'); await p.waitForSelector('#drop:not([hidden])');
  await p.setInputFiles('#file', '/i/fw-B.itb'); await p.waitForSelector('#result button', { timeout: 60000 }); const r = await p.textContent('#result'); ok('package is described before writing', r.includes('BE85 system B') && r.includes('现有设置会保留') && r.includes('uboot2'), r.slice(0, 150)); await p.screenshot({ path: '/o/web-ready.png' });
  await p.click('#result button >> nth=0'); await p.waitForFunction(() => /\d %/.test(document.querySelector('#ptext').textContent), null, { timeout: 20000 }); await p.screenshot({ path: '/o/web-writing.png' });
  await p.waitForSelector('#result .ok', { timeout: 120000 }); ok('finished', (await p.textContent('#result')).includes('写入完成')); await p.screenshot({ path: '/o/web-done.png' });
  await p.waitForFunction(() => document.querySelector('#net').className == '', null, { timeout: 40000 }); ok('unit went away for the restart, message stays', (await p.textContent('#result')).includes('写入完成'));
  ok('no script errors', !errs.filter(e => !/ERR_|Failed to load|Failed to fetch/.test(e)).length, errs.slice(0, 5)); await b.close();
})().catch(e => { console.log('FAIL browser', e); process.exit(1); });
