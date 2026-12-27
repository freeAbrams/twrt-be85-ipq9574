from lib import *
ok = lambda n, c, x='': print(('PASS ' if c else 'FAIL ') + n, x, flush=True)
L = 0x60000000; IP = r'REPORT version|Jumping to AARCH64|RECOVERY \((.*)\)|be85-boot2# '
def where(e):
    """what the second stage decided"""
    e.expect(r'be85: booting the system|be85: booting the stock firmware|be85: RECOVERY \(.*\)', 60)
    m = re.findall(r'be85: (booting the system|booting the stock firmware|RECOVERY \(.*\))', e.log); return m[-1]
# --- boot counter: three unconfirmed boots, then stock once, then the system again
img = fresh('p1'); seq = []
for k in range(6): e = Emu(img, 'p1'); seq.append(where(e)); e.expect('Jumping to AARCH64', 60); e.kill()
ok('boot counter', seq == ['booting the system'] * 3 + ['booting the stock firmware'] + ['booting the system'] * 2, seq)
# --- boot_target / boot_once
_, e = boot(img, 'p1', '', keys='tpl'); cmd(e, 'be85 set boot_target stock'); e.kill(); e = Emu(img, 'p1'); a = where(e); e.kill()
_, e = boot(img, 'p1', '', keys='tpl'); cmd(e, 'be85 set boot_target'); cmd(e, 'be85 set boot_once stock'); e.kill()
r = []
for k in range(2): e = Emu(img, 'p1'); r.append(where(e)); e.expect('Jumping to AARCH64', 60); e.kill()
ok('boot_target', a == 'booting the stock firmware', a); ok('boot_once', r == ['booting the stock firmware', 'booting the system'], r)
# --- WPS held
e = Emu(img, 'p1', buttons='wps', button_ms=600000); w = where(e); 
try: e.expect('web server on 192.168.0.1', 60); h = True
except Exception as x: h = str(x)[-300:]
ok('WPS button', w == 'RECOVERY (WPS button held)' and h is True, (w, h)); e.kill()
# --- nobody uses the recovery page: ten minutes later the unit starts again
_, e = boot(img, 'p1', '', keys='tpl'); cmd(e, 'be85 set bootcount'); cmd(e, 'be85 set boot_once recovery'); e.kill(); e = Emu(img, 'p1', reboot=True); w = where(e); t = time.time(); r = []
try: e.expect('nobody used the recovery page, starting again', 900); r.append('%d s of real time' % (time.time() - t)); r.append(where(e))
except Exception as x: r = str(x)[-300:]
ok('recovery page gives up', w == 'RECOVERY (requested)' and r[-1] == 'booting the system', (w, r)); e.kill()
# --- write guard: boot chain, data partitions, whole chip, bad block marker, across the slot border
_, e = boot(img, 'p1', '', keys='tpl'); n0 = len(e.nand_ops()); bl = []
for c in ('nand erase 0xa00000 0x20000', 'nand erase 0x980000 0x40000', 'nand erase 0x6f00000 0x20000', 'nand erase 0xb80000 0x200000', 'nand erase.chip -y', 'nand write 0x50000000 0x0 0x20000',
          'nand write 0x50000000 0x7480000 0x800', 'nand write.raw 0x50000000 0xa00000 1', 'nand markbad 0x0', 'nand write 0x50000000 0x6ee0000 0x40000', 'nand scrub -y 0xa00000 0x20000'):
    o = cmd(e, c); bl.append((c, 'BLOCKED' in o))
bad = blocks(e) - S0 - S1; ok('write guard', not bad and all(b for c, b in bl if 'chip' not in c), ('blocks changed outside slots', sorted(bad), [c for c, b in bl if not b])); e.kill()
