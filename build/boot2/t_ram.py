"""First installation over the serial console: the second stage runs from RAM on an otherwise untouched unit."""
from t_flash import *
img = H + '/run/ram1.nand'; shutil.copyfile(H + '/run/stock.nand', img); before = open(img, 'rb').read()
e = Emu(img, 'ram1', load=[(O + 'uboot2.itb', 0x60000000), (O + 'fw-B.itb', 0x62000000)]); e.expect('stop autoboot', 60); e.send('tpl'); e.expect('^IPQ9574# ', 60); n0 = len(e.nand_ops())
e.send('bootm 0x60000000#config@BE85_2_0_0\n'); e.expect('be85-boot2 \\(', 60); e.expect('stop autoboot', 60); e.send('tpl'); e.expect('^be85-boot2# ', 60)
o = cmd(e, 'be85 status'); print('   ', [x for x in o.splitlines() if x.startswith(('be85', 'other', 'system', 'usable'))]); ok('RAM start and status write nothing', len(e.nand_ops()) == n0, (n0, len(e.nand_ops())))
o = cmd(e, 'be85 flash 62000000 %x' % os.path.getsize(O + 'fw-B.itb'), 300); print('   ', [x for x in o.splitlines() if x.startswith('be85')]); ok('first installation', 'update complete' in o and state(img)[:3] == ('B', True, True), state(img)); ok('only slot 1 written', not (blocks(e) - S1), len(blocks(e)))
e.send('be85 boot system\n'); e.expect('REPORT version', 250); r = report(e, 60); ok('new system starts without touching the U-Boot environment', get(r, 'version') == ['B'] and N.env(img).get(b'tp_boot_idx') is None, get(r, 'cmdline')); e.kill()
a = open(img, 'rb').read(); lim = N.SLOT[1] // 2048 * 2112; end = (N.SLOT[1] + N.SLOTSZ) // 2048 * 2112; ok('flash outside slot 1 is bit-identical', a[:lim] == before[:lim] and a[end:] == before[end:])
e = Emu(img, 'ram1'); _, m = (e.expect('Jumping to AARCH64', 90), e.expect(r'Kernel command line: .*\n', 60))[1]; ok('next power-on still starts the stock firmware', 'ubi.mtd=rootfs ' in m.group(0) and 'be85' not in e.log); e.kill()
