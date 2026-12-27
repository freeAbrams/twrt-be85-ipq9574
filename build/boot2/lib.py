import sys, os, shutil, time, re; H2 = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H2, H2 + '/../emu']
import emu; from emu import *; import nandimg as N, ubidump as U
O = H2 + '/out/'
def fresh(name, slotimg='slot-A.ubi', **envs):
    """copy of the unit's flash with a system installed in slot 1, as `mtd write` + `fw_setenv tp_boot_idx 1` would do from the stock firmware"""
    img = H + '/run/%s.nand' % name; shutil.copyfile(H + '/run/stock.nand', img); os.chmod(img, 0o600)
    if slotimg: N.write(img, N.SLOT[1], open(O + slotimg, 'rb').read(), N.SLOTSZ); envs.setdefault('tp_boot_idx', 1)
    N.setenv(img, **envs); return img
def boot(img, name, pats, t=200, keys=None, **o):
    """power on, wait for a pattern, return (index, emulator); keys='tpl' stops the second stage"""
    e = Emu(img, name, **o)
    if keys: e.expect('be85-boot2 \\('); e.expect('stop autoboot'); e.send(keys); e.expect('^be85-boot2# ', 60); return 0, e
    i, _ = e.expect(pats, t); return i, e
def report(e, t=30): 
    e.expect('REPORT end', t); r = re.findall(r'^REPORT (\S+) ?(.*)$', e.log[e.log.rfind('REPORT version'):], re.M); return r
def get(r, k): return [b for a, b in r if a == k]
P = 'be85-boot2# '
def cmd(e, c, t=120): return e.cmd(c, prompt='^' + P, t=t)
def blocks(e): return set(e.touched_blocks())
S0, S1 = set(range(120, 504)), set(range(504, 888))        # block numbers of the two slots
