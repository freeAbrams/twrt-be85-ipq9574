// Drives LuCI in the virtual machine (python3 test/t_wifi.py --keep must be running): wireless page, MLO, beamforming, region.
const { chromium } = require('playwright'); const URL = 'http://127.0.0.1:8085/cgi-bin/luci', OUT = __dirname + '/../out/shots/';
const { execFileSync } = require('child_process');
const ssh = c => execFileSync('ssh', ['-i', __dirname + '/../out/vm-key', '-p', '2285', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null', '-o', 'LogLevel=ERROR', '-o', 'BatchMode=yes', 'root@127.0.0.1', c]).toString();
const ok = (n, c, x = '') => console.log((c ? 'PASS ' : 'FAIL ') + n, x);
(async () => {
  const b = await chromium.launch(), p = await (await b.newContext({ viewport: { width: 1280, height: 1000 }, deviceScaleFactor: 2, locale: process.env.UILANG || 'en-US' })).newPage(), errs = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('dialog', d => d.accept());
  await p.goto(URL); await p.fill('input[name=luci_password]', ''); await p.click('button.cbi-button-positive, .btn.cbi-button-positive, input[type=submit]'); await p.waitForSelector('#mainmenu, .nav');
  await p.goto(URL + '/admin/network/wireless'); await p.waitForSelector('text=mixed', { timeout: 60000 }); await p.waitForTimeout(4000); await p.screenshot({ path: OUT + 'wireless.png' });
  const names = await p.$$eval('.cbi-section-table-row, tr.cbi-section-table-row', r => r.map(x => x.innerText.replace(/\s+/g, ' ').slice(0, 130))); console.log(names.join('\n'));
  const edit = async ssid => { await p.locator('tr.cbi-section-table-row', { hasText: ssid }).locator('button', { hasText: /Edit|编辑/ }).click(); await p.waitForSelector('.modal .cbi-section', { timeout: 60000 }); await p.waitForTimeout(1500); };
  const save = async () => { await p.locator('.modal button.cbi-button-positive, .modal button.cbi-button-save').last().click(); await p.waitForFunction(() => !document.body.classList.contains('modal-overlay-active'), null, { timeout: 40000 }); await p.waitForTimeout(1500); };
  await edit('mixed');
  ok('BE mode offered', (await p.$$eval('.modal select.mode option', o => o.map(x => x.value))).includes('be'));
  await p.selectOption('.modal select.mode', 'be'); await p.waitForTimeout(300); await p.selectOption('.modal select.htmode', 'EHT80');
  const mlo = p.locator('.modal [data-name=mlo_group]');
  ok('MLO field shown', await mlo.isVisible()); await mlo.scrollIntoViewIfNeeded(); await p.screenshot({ path: OUT + 'edit-mlo.png' });
  const pick = async () => { await mlo.locator('.cbi-dropdown').click(); await mlo.locator('.cbi-dropdown li[data-value=mlo]').first().click(); await p.waitForTimeout(300); };
  await pick();
  await p.locator('.modal .cbi-tabmenu li', { hasText: /Advanced|高级/ }).first().click(); await p.waitForTimeout(300);
  ok('beamforming is on by default', await p.locator('.modal [data-name=beamforming] input[type=checkbox]').isChecked()); await p.screenshot({ path: OUT + 'edit-advanced.png' });
  await p.locator('.modal [data-name=beamforming] input[type=checkbox]').evaluate(x => x.click()); await save();
  // second link of the MLD
  await edit('six'); await p.selectOption('.modal select.mode', 'be'); await p.waitForTimeout(300); await p.selectOption('.modal select.htmode', 'EHT80'); await pick(); await save();
  await p.screenshot({ path: OUT + 'wireless-after.png' });
  await p.locator('.cbi-page-actions .cbi-button-apply, .cbi-page-actions .cbi-button-positive').first().click(); await p.waitForTimeout(45000); await p.screenshot({ path: OUT + 'applied.png' });
  await p.goto(URL + '/admin/system/be85'); await p.waitForSelector('select'); await p.waitForTimeout(2500); await p.screenshot({ path: OUT + 'be85.png' });
  ok('region selectable', (await p.$$eval('select option', o => o.map(x => x.value))).join() === 'JP,US');
  await p.goto(URL + '/admin/status/overview'); await p.waitForTimeout(6000); await p.screenshot({ path: OUT + 'overview.png' });
  ok('no script errors on the wireless page', !errs.length, errs.join(' | '));
  await b.close();
})().catch(e => { console.log('FAIL', e.message.split('\n').slice(0, 6).join(' / ')); process.exit(1); });
