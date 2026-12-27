"""Ways back: stock reset-button recovery with the official file on a merged unit, lost U-Boot environment, damaged volumes, system in slot 0."""
from t_flash import *; import struct
FW = R + '/fw-analysis/be85-official-1.3.0/be85-v2-1.3.0-26090112.bin'; sy = {n: a for a, n in syms(R + '/build/uboot/src-stock/u-boot')}
def where(e, t=60):
    e.expect(r'be85: booting the system|be85: booting the stock firmware|be85: RECOVERY \(.*\)', t); return re.findall(r'be85: (booting the system|booting the stock firmware|RECOVERY \(.*\))', e.log)[-1]
def merged(name): img = H + '/run/%s.nand' % name; shutil.copyfile(H + '/run/merged-clean.nand', img); return img
def official(img, name):
    """call the stock nm_upgradeFirmware() the way the stock web page does, with the official file in RAM"""
    f = sy['nm_upgradeFirmware'] | 1; code = (0xe59f0008, 0xe59f1008, 0xe59f3008, 0xe12fff13, 0x60000000, os.path.getsize(FW), f)      # ldr r0,buf; ldr r1,size; ldr r3,func; bx r3
    e = Emu(img, name, load=[(FW, 0x60000000)]); e.expect('stop autoboot', 60); e.send('tpl'); e.expect('^IPQ9574# ', 60)
    for k, w in enumerate(code): e.cmd('mw.l %x %x' % (0x43000000 + 4 * k, w))
    e.cmd('dcache off')        # RAM outside U-Boot is mapped execute-never
    o = e.cmd('go 0x43000000', t=300); w = blocks(e); e.kill(); return o, w
img = merged('r1'); o, w = official(img, 'r1'); print('   ', [x for x in o.splitlines() if x.strip()][-6:]); print('   env tp_boot_idx', N.env(img).get(b'tp_boot_idx'), 'blocks written: slot 0', len(w & S0), 'slot 1', len(w & S1), 'env/other', sorted(w - S0 - S1))
e = Emu(img, 'r1'); e.expect('Jumping to AARCH64|be85-boot2', 60); _, m = e.expect(r'Kernel command line: .*\n', 60); e.expect(r'BDF\] update bdf', 250); ok('official rescue on a merged unit starts the stock firmware', 'be85' not in e.log and 'ubi.mtd=rootfs ' in m.group(0), m.group(0).strip()); e.kill()
a = N.read(img, N.SLOT[0], 0x2600000); b = N.read(H + '/run/stock.nand', N.SLOT[0], 0x2600000); print('   uboot2 slot still intact after the rescue:', state(img)[:3])
N.setenv(img, tp_boot_idx=1); e = Emu(img, 'r1'); ok('tp_boot_idx=1 goes back to the own system', where(e) == 'booting the system'); print('   other slot now:', re.findall(r'be85: slot \d is (.*)', e.log)); e.kill()
# U-Boot environment completely lost
for nm, im in (('dual', fresh('r2')), ('merged', merged('r3'))):
    N.write(im, N.ENV, b'', N.ENVSZ); e = Emu(im, 'r2')
    try: w = where(e, 90)
    except Exception as x: w = str(x)[-700:]
    k = 'Jumping to AARCH64' in e.log or 'be85' in e.log; print('   lost U-Boot env, %s layout: %s' % (nm, w)); print('   ', re.findall(r'(do_boot \d failed.*|Config not available|Manual device.*|curent index.*)', e.log)); e.kill()
# damaged volumes
img = fresh('r4'); d = bytearray(N.read(img, N.SLOT[1], N.SLOTSZ)); i = d.find(open(O + 'linux.itb', 'rb').read(4096)[2048:4096]); d[i + 300000 // 0x20000 * 0x20000 + 9000:i + 300000 // 0x20000 * 0x20000 + 9100] = os.urandom(100); N.write(img, N.SLOT[1], bytes(d), N.SLOTSZ)
e = Emu(img, 'r4'); w = where(e); e.expect('be85: booting the stock|Jumping to AARCH64|be85: RECOVERY', 90); x = re.findall(r'be85: (booting .*|RECOVERY.*|bootm returned)', e.log); ok('damaged kernel falls back to the stock firmware', any('stock' in y for y in x), x); e.kill()
# system in slot 0, stock in slot 1
img = H + '/run/r5.nand'; shutil.copyfile(H + '/run/stock.nand', img); N.write(img, N.SLOT[1], N.read(img, N.SLOT[0], N.SLOTSZ), N.SLOTSZ); N.write(img, N.SLOT[0], open(O + 'slot-A.ubi', 'rb').read(), N.SLOTSZ)
_, e = boot(img, 'r5', 'REPORT version', 250); r = report(e, 60); ok('system in slot 0', any('be85.slot=0' in x for x in get(r, 'cmdline')) and any('mtd15' in x and '"system"' in x for x in get(r, 'mtd')) and any('mtd16' in x and '"stock"' in x for x in get(r, 'mtd')), get(r, 'cmdline')); e.kill()
_, e = boot(img, 'r5', '', keys='tpl'); cmd(e, 'be85 set boot_once stock'); e.kill(); e = Emu(img, 'r5'); w = where(e); _, m = (e.expect('Jumping to AARCH64', 60), e.expect(r'Kernel command line: .*\n', 60))[1]; e.expect(r'BDF\] update bdf', 250); ok('stock in slot 1', 'ubi.mtd=rootfs_1 ' in m.group(0), m.group(0).strip()); e.kill()
