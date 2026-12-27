"""What a user of firmware 20261227 does: new package through the old recovery page, then the next update through the new page.
usage: t_oldpage.py <old be85-slot.ubi> <new be85-install.itb>"""
from t_web import *
old, pkg = map(os.path.abspath, sys.argv[1:3]); img = H + '/run/old.nand'; shutil.copyfile(H + '/run/stock.nand', img); os.chmod(img, 0o600); N.write(img, N.SLOT[1], open(old, 'rb').read(), N.SLOTSZ); N.setenv(img, tp_boot_idx=1)
def start(e): i, _ = e.expect(['Please press Enter to activate this console', 'procd: - init complete -', 'Kernel panic'], 400); e.kill(); return i < 2 and 'be85: booting the system' in e.log
n = net.Net('old', ip='192.168.0.100/24'); e = Emu(img, 'old', icount=None, net=n, buttons='wps', button_ms=600000); e.expect('Start web server', 120); time.sleep(6)
r = subprocess.run(['docker', 'run', '--rm', '--network', 'container:' + n.c, '--ipc', 'host', '-u', '%d:%d' % (os.getuid(), os.getgid()), '-e', 'HOME=/tmp', '-v', H2 + '/t_oldpage.js:/t.js:ro', '-v', pkg + ':/pkg.itb:ro', net.IMG, 'node', '/t.js'], capture_output=True, text=True, timeout=300); e.kill(); n.close()
ok('upload through the old page', 'Successful' in r.stdout, r.stdout.strip()[-300:]); ok('new uboot2 is in place', U.data(U.volumes(img, 1)['kernel']).startswith(open(O + 'uboot2.itb', 'rb').read())); ok('new system starts', start(Emu(img, 'old')))
w = Web(img, 'old'); a = w.post('upload', open(pkg, 'rb').read()); r = w.install(200); ok('update through the new page', a.get('ok') == 1 and r[-1][0] == 'done', a.get('name')); w.close(); ok('and starts again', start(Emu(img, 'old')))
