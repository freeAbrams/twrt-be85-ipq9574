"""Cut the power after N flash operations, then power on again and see what starts.  usage: t_power.py <scenario> <points>"""
from t_flash import *; import random, threading
SC = {'dual-update':   ('fw-B.itb', lambda e: flash(e, 'fw-B.itb')),        # old system removed first, stock firmware is the fallback
      'merged-update': ('fw-B.itb', lambda e: flash(e, 'fw-B.itb')),        # both versions present, atomic switch
      'merge':         (None, lambda e: cmd(e, 'be85 merge erase-stock-firmware', 200)),
      'settings':      (None, lambda e: [cmd(e, 'be85 set bootlimit %d' % i) for i in (4, 5, 6)])}
def base(sc):
    if sc != 'merged-update': return fresh('pw-base-' + sc)
    img = fresh('pw-base-' + sc); e = con(img, 'pw-base'); cmd(e, 'be85 merge erase-stock-firmware', 200); e.kill()
    # drop the pre-merge overlay so that the update takes the atomic path, as on every later update
    e = con(img, 'pw-base'); cmd(e, 'ubi part slot1'); cmd(e, 'ubi remove rootfs_data_old'); e.kill(); return img
def one(a):
    sc, src, n, k = a; img = H + '/run/pw-%s-%d.nand' % (sc, k); shutil.copyfile(src, img); name = 'pw-%s-%d' % (sc, k); f, act = SC[sc]
    try:
        e = con(img, name, f, powercut=n)
        try: act(e); cut = False
        except EOFError: cut = True
        e.kill(); e = Emu(img, name)
        try: w = where(e)
        except Exception as x: return n, cut, 'STUCK ' + str(x)[-300:], None, False
        go = True
        if 'RECOVERY' not in w:
            try: e.expect('Jumping to AARCH64', 60)
            except Exception as x: go = False
        dup = 'rootfs_data' in U.volumes(img, 0) and 'rootfs_data' in U.volumes(img, 1); lay = re.findall(r'be85: slot \d is (.*)', e.log)[-1:]; e.kill(); return n, cut, w, state(img)[:3] + (lay, 'DUPLICATE OVERLAY' if dup else ''), go
    except Exception as x: return n, None, 'ERROR ' + repr(x)[-400:], None, False
    finally:
        if os.path.exists(img): os.unlink(img)
def where(e):
    e.expect(r'be85: booting the system|be85: booting the stock firmware|be85: RECOVERY \(.*\)', 60); return re.findall(r'be85: (booting the system|booting the stock firmware|RECOVERY \(.*\))', e.log)[-1]
if __name__ == '__main__':
    sc, pts = sys.argv[1], int(sys.argv[2]); src = base(sc); img = H + '/run/pw-dry.nand'; shutil.copyfile(src, img)
    e = con(img, 'pw-dry-' + sc, SC[sc][0]); a = len(e.nand_ops()); SC[sc][1](e); b = len(e.nand_ops()); e.kill(); os.unlink(img)
    random.seed(7); L2 = sorted(set([a + 1, a + 2] + random.sample(range(a + 1, b + 1), min(pts, b - a)) + list(range(max(a + 1, b - 40), b + 1, 2 if b - a > 60 else 1))))
    print(sc, 'flash operations of the step: %d..%d, %d cut points' % (a + 1, b, len(L2)), flush=True)
    with ThreadPoolExecutor(6) as ex: R = list(ex.map(one, [(sc, src, n, k) for k, n in enumerate(L2)]))
    from collections import Counter
    for k, v in Counter((r[1], r[2][:60], str(r[3]), r[4]) for r in R).items(): print('  %3d x cut=%s -> %s | %s | kernel started=%s' % (v, *k))
