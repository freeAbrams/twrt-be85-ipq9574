"""Stock firmware started directly versus through the second stage: command line, device tree, kernel log."""
from lib import *; import subprocess, difflib
def run(img, name, first=None):
    i, e = boot(img, name, r'Booting Linux on physical CPU', 120)
    a = int(re.findall(r'Loading Device Tree to ([0-9a-f]+)', e.log)[-1], 16); f = e.d + '/fdt.bin'
    _, m = e.expect(r'Kernel command line: .*\n', 60); cl = m.group(0).strip()
    e.mon('pmemsave %#x 0x20000 "%s"' % (a, f)); time.sleep(0.5); d = open(f, 'rb').read(); n = int.from_bytes(d[4:8], 'big'); open(f, 'wb').write(d[:n])
    dts = subprocess.run(['dtc', '-I', 'dtb', '-O', 'dts', '-q', f], capture_output=True, text=True).stdout
    e.expect(r'BDF\] update bdf', 200); l = e.log; b = blocks(e); e.kill(); return cl, dts, l, b, hex(a)
b = run(fresh('s0', None), 's0')
img = fresh('s1'); _, e = boot(img, 's1', '', keys='tpl'); print(cmd(e, 'be85 set boot_once stock')[-200:]); e.kill()
c = run(img, 's1')
print('direct :', b[0]); print('uboot2 :', c[0]); print('fdt at', b[4], c[4]); print('command line equal:', b[0] == c[0])
d = [x for x in difflib.unified_diff(b[1].splitlines(), c[1].splitlines(), lineterm='', n=0) if not x.startswith(('---', '+++', '@@'))]
print('device tree lines', len(b[1].splitlines()), 'differences', len(d)); print('\n'.join(MAC.sub('<MAC>', x) for x in d[:40]))
strip = lambda l: [re.sub(r'(0x)?[0-9a-fA-F]*\d[0-9a-fA-F]*', '#', re.sub(r'^\[ *[0-9.]+\] ', '', x)) for x in l[l.find('Booting Linux'):].splitlines()]
kb, kc = set(strip(b[2])), set(strip(c[2])); print('kernel/user log lines only in direct boot:', len(kb - kc), ' only via uboot2:', len(kc - kb))
print('\n'.join('  + ' + x[:150] for x in sorted(kc - kb)[:25])); print('\n'.join('  - ' + x[:150] for x in sorted(kb - kc)[:25]))
print('writes direct: outside slots', sorted(b[3] - S0 - S1), '| via uboot2: outside slots', sorted(c[3] - S0 - S1), ' stock slot', sorted(c[3] & S0), 'direct stock slot', sorted(b[3] & S0))
