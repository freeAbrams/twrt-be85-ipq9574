"""States of the overlay that one or two power cuts around an update can leave, built by hand: what does the next start make of them?"""
from t_upcut import *
U = '/overlay/upper'; NEW = 'mkdir -p %s.new /tmp/n/etc; echo new > /tmp/n/etc/which; tar czf %s.new/sysupgrade.tgz -C /tmp/n etc; ' % (U, U); GONE = 'mv %s %s.old; ' % (U, U)
ID, OTHER = '/usr/libexec/be85/volumes id > %s.id; ' % U, 'echo 0123456789abcdef0123456789abcdef > %s.id; ' % U
HALF = 'ubimkvol /dev/%s -N ubi_rootfs_new -s 126976 > /dev/null; '        # uboot2 lost power while it installed something else
CASES = {   # commands -> which overlay must be in use
    'prepared, volume names not changed':                          (NEW + OTHER, 'old'),
    'names changed, overlay not swapped':                          (NEW + ID, 'new'),
    'cut between the two renames':                                 (NEW + ID + GONE, 'new'),
    'the same, then a half installed package':                     (NEW + ID + GONE + HALF, 'new'),
    'prepared, then another package from the boot loader':         (NEW + OTHER, 'old'),
    'cut between the two renames, then another package':           (NEW + OTHER + GONE, 'old'),
    'preparation not finished':                                    (NEW, 'old'),
    'preparation not finished, overlay moved away':                (NEW + GONE, 'old'),
    'only the old overlay under its other name':                   (GONE, 'old'),
    'swapped, leftovers not removed':                              ('mkdir -p %s.old/etc; echo older > %s.old/etc/which; ' % (U, U) + ID, 'old'),
    'names changed, leftover of an earlier update':                ('mkdir -p %s.old/etc; echo older > %s.old/etc/which; ' % (U, U) + NEW + ID, 'new')}
def case(a):
    k, (n, (c, want)), src = a; name = 'ov-%d' % k; img = H + '/run/%s.nand' % name; shutil.copyfile(src, img)
    try:
        e = Emu(img, name); booted(login(e)); sh(e, 'echo old > /etc/which; sync'); u = sh(e, '/usr/libexec/be85/volumes dev ubi_rootfs').split('_')[0]
        sh(e, (c % u if '%s' in c else c) + 'sync', 100); s = sh(e, 'ls /overlay'); e.kill(); r = []
        for _ in range(2):        # the second start must find nothing left to do
            e = Emu(img, name); login(e); r.append((sh(e, 'cat /etc/which'), sorted(re.sub(r'\x1b\[[0-9;]*m', '', sh(e, 'ls /overlay')).split()), 'finishing' in e.log)); e.kill()
        good = all(x[0] == want and x[1] == ['upper', 'work'] for x in r) and r[0][2] == (want == 'new') and not r[1][2]
        return n, good, (re.sub(r'\x1b\[[0-9;]*m', '', s).split(), r)
    except Exception as x: return n, False, repr(x)[-300:]
    finally: os.path.exists(img) and os.unlink(img)
if __name__ == '__main__':
    src = base()
    with ThreadPoolExecutor(12) as ex: [ok(*r) for r in ex.map(case, [(k, x, src) for k, x in enumerate(CASES.items())])]
    os._exit(0)
