"""Power cuts while sysupgrade prepares the overlay, changes the volume names and swaps the overlay.
Afterwards either the old system runs with its overlay, or the new one with nothing but the saved configuration.  usage: t_upcut.py [points]"""
from t_upgrade import *; from concurrent.futures import ThreadPoolExecutor; from collections import Counter
def paused(r):
    """test root file system that waits for a key before the last part of the update, so that the cut can be placed"""
    p = r + '/lib/upgrade/platform.sh'; s = open(p).read(); a = '	# The overlay starts empty and takes'; assert s.count(a) == 1
    open(p, 'w').write(s.replace(a, '	sync; echo "PAUSE"; read -r x < /dev/console\n' + a)); cc = glob.glob(H3 + '/../sdk/staging_dir/toolchain*/bin/aarch64-openwrt-linux-gcc')[0]
    subprocess.run([cc, '-O1', '-static', '-o', r + '/usr/bin/memcat', H3 + '/memcat.c'], check=True, env=dict(os.environ, STAGING_DIR=H3 + '/../sdk/staging_dir'))
def base():
    squash(paused, 'root-cut.sqfs'); subprocess.run(['python3', 'pack.py', 'slot', FW + 'cut-slot.ubi', 'out/uboot2.itb', 'out/linux.itb', FW + 'root-cut.sqfs'], check=True, cwd=H2, stdout=subprocess.DEVNULL)
    img = fresh('uc-base', '../../fw/out/cut-slot.ubi'); _, e = boot(img, 'uc-base', '', keys='tpl'); cmd(e, 'be85 merge erase-stock-firmware', 300); cmd(e, 'be85 set bootargs_extra mem=896M'); e.kill()
    e = Emu(img, 'uc-base'); booted(login(e)); sh(e, 'until [ "$(readlink /overlay/.fs_state)" = 2 ]; do sleep 2; done', 300)        # an overlay without this mark is emptied at the next start
    sh(e, 'uci set system.@system[0].hostname=KEEPME; uci commit; echo extra > /etc/not-in-backup; fw_setenv bootcount; sync'); time.sleep(2); e.kill(); return img
def update(img, name, k):
    """k: flash operation after the pause at which the power fails, 0 = never; returns the number of operations after the pause"""
    e = Emu(img, name, load=[(O2 + 'v2.itb', AD)]); login(e); put(e, O2 + 'v2.itb', 'v2.itb'); e.send('sysupgrade /tmp/v2.itb\n'); e.expect('^PAUSE', 900); time.sleep(1); a = len(e.nand_ops())
    if k: e.mon('qom-set /machine powercut %d' % (a + k))
    e.send('\n')
    try: e.expect('Update complete', 300); cut = False
    except EOFError: cut = True
    n = len(e.nand_ops()) - a; e.kill(); return n, cut
def check(img, name):
    e = Emu(img, name); w = e.expect([r'be85: booting the system', r'be85: booting the stock', r'RECOVERY'], 100)[0]
    if w: e.kill(); return 'NOT STARTED'
    a = e.pos; fin = 'finishing' if e.expect(['- finishing the update -', 'Please press Enter to activate'], 500)[0] == 0 else ''; e.pos = a
    login(e); r = sh(e, 'cat /etc/be85-version; uci get system.@system[0].hostname; cat /etc/not-in-backup; ls /overlay; /usr/libexec/be85/volumes dev ubi_rootfs_new', 100); e.kill()
    new, keep, extra, left = 'V2-TEST' in r, 'KEEPME' in r, re.search('^extra$', r, re.M) is not None, re.search(r'upper\.(new|old)', r) is not None
    return ('new' if new else 'old') + (' OK' if keep and extra != new and not left else ' WRONG ' + repr(r)[-300:]) + (', ' + fin if fin else '')
def one(a):
    k, src = a; name = 'uc-%d' % k; img = H + '/run/%s.nand' % name; shutil.copyfile(src, img)
    try: n, cut = update(img, name, k); return k, cut, check(img, name)
    except Exception as x: return k, None, 'ERROR ' + repr(x)[-300:]
    finally: os.path.exists(img) and os.unlink(img)
if __name__ == '__main__':
    pts = int(sys.argv[1]) if len(sys.argv) > 1 else 24; variant(); src = base(); dry = H + '/run/uc-dry.nand'; shutil.copyfile(src, dry)
    n, _ = update(dry, 'uc-dry', 0); w = check(dry, 'uc-dry'); os.unlink(dry); print('operations after the pause: %d, without a cut: %s' % (n, w), flush=True)
    if n < pts or w != 'new OK': ok('reference run without a power cut', False); os._exit(1)
    ks = sorted({max(1, round(n * i / pts)) for i in range(pts + 1)})
    with ThreadPoolExecutor(12) as ex: R = list(ex.map(one, [(k, src) for k in ks]))
    for r in R: print('  cut at %4d (happened: %s) -> %s' % r)
    ok('every power cut leaves a consistent system', w == 'new OK' and all(re.fullmatch('(old|new) OK(, finishing)?', r[2]) for r in R), dict(Counter(r[2][:20] for r in R))); os._exit(0)
