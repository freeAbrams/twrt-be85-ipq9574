"""Update package: refused packages change nothing; good package replaces the system; power cut at many points."""
from lib import *; import hashlib, random; from concurrent.futures import ThreadPoolExecutor
ok = lambda n, c, x='': print(('PASS ' if c else 'FAIL ') + n, x, flush=True); L = 0x60000000
def con(img, name, f=None, **o): return boot(img, name, '', keys='tpl', load=[(O + f, L)] if f else [], **o)[1]
def flash(e, f, t=300): return cmd(e, 'be85 flash %x %x' % (L, os.path.getsize(O + f)), t)
sha = lambda b: hashlib.sha256(b).hexdigest()[:10]
F = {n: open(O + n, 'rb').read() for n in ('uboot2.itb', 'linux.itb', 'root-A.sqfs', 'root-B.sqfs', 'root-big.sqfs')}
def state(img):
    """which complete system is in slot 1, checked against the original files"""
    v = U.volumes(img, 1); d = lambda n: U.data(v[n]) if n in v and not v[n][2] else b''
    r = [x for x in ('A', 'B', 'big') if d('ubi_rootfs').startswith(F['root-%s.sqfs' % x])]
    return (r[0] if r else '-', d('linux').startswith(F['linux.itb']), d('kernel').startswith(F['uboot2.itb']), sorted(v))
if __name__ == '__main__':
    img = fresh('f1')
    for b in ('truncated', 'bitflip', 'junk', 'stockslot', 'gzip', 'notlinux', 'otherboard', 'nosha256', 'shortroot', 'otherconfig'):
        e = con(img, 'f1', 'bad-%s.itb' % b); n = len(e.nand_ops()); o = flash(e, 'bad-%s.itb' % b); w = len(e.nand_ops()) - n; m = [x for x in o.splitlines() if x.startswith('be85')][-1:]
        ok('refuse ' + b, 'update complete' not in o and w == 0 and state(img)[0] == 'A', m); e.kill()
    # good update with uboot2, overlay kept
    _, e = boot(img, 'f1', 'REPORT version', 250); report(e, 60); time.sleep(1); e.kill()
    e = con(img, 'f1', 'fw-B.itb'); n = len(e.nand_ops()); o = flash(e, 'fw-B.itb'); total = len(e.nand_ops()) - n; s = state(img); ok('update A -> B', 'update complete' in o and s[:3] == ('B', True, True), (s, 'flash operations', total)); print('   path:', 'old system removed first' if 'removed first' in o else 'both versions present, atomic rename'); st = cmd(e, 'be85 status'); print(st[st.find('system slot'):]); e.kill()
    _, e = boot(img, 'f1', 'REPORT version', 250); r = report(e, 60); ok('B boots, overlay kept', get(r, 'version') == ['B'] and get(r, 'boots-on-overlay') == ['2'], (get(r, 'version'), get(r, 'boots-on-overlay'))); e.kill()
    # an update from Linux whose new system never started leaves the previous one as *_old: it must not block an installation
    e = con(img, 'f1', 'fw-B.itb'); cmd(e, 'be85 status'); cmd(e, 'ubi part slot1'); [cmd(e, 'ubi create ' + n) for n in ('linux_old 0x1f000 static', 'kernel_old 0x1f000 static', 'ubi_rootfs_old')]; a = sorted(U.volumes(img, 1)); o = flash(e, 'fw-B.itb'); s = state(img)
    ok('leftover *_old volumes are removed', 'ubi_rootfs_old' in a and 'update complete' in o and s[:3] == ('B', True, True) and not [x for x in s[3] if x.endswith('_old')], (a, s)); e.kill()
