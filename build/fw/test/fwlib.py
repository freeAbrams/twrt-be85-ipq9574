"""Boot the real firmware in the BE85 emulator (stock U-Boot -> uboot2 -> stock kernel -> our root file system)."""
import sys, os, re, time
H3 = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H3, H3 + '/../../boot2']
from lib import *
SLOT = '../../fw/out/be85-slot.ubi'; FW = H3 + '/../out/'
PS = r'root@[^#\n]*# '
ok = lambda n, c, x='': print(('PASS ' if c else 'FAIL ') + n, x, flush=True)
def login(e, t=500):
    e.expect('Please press Enter to activate', t); end = time.time() + t
    while time.time() < end:
        e.send('\n')
        try: e.expect(PS, 10); break
        except TimeoutError: pass
    e.send('dmesg -n 1\n'); e.expect(PS, 60); return e
def booted(e, t=600):
    """wait until every init script has run"""
    end = time.time() + t
    while time.time() < end:
        if 'yes' in sh(e, '[ -e /tmp/qca-wifi.state ] && ! grep -q loading /tmp/qca-wifi.state && pidof uhttpd > /dev/null && echo yes', 200): return e
        sh(e, 'sleep 20', 200)
    raise TimeoutError('boot did not finish')
def sh(e, c, t=60):
    """run a command on the console, return its output"""
    # both marks differ from their echo on the command line, which the shell wraps at 80 columns
    e.send('echo "<<$((40+1))<<"; ' + c + '; echo ">>$((40+2))>>"\n'); e.expect('>>42>>', t); s = e.log[:e.log.rfind('>>42>>')]; return s[s.rfind('<<41<<') + 6:].replace('\r', '').strip()

import subprocess, shutil, glob
def squash(edit, out):
    """copy of the built root file system with changes made by edit(root)"""
    r = FW + 'root-test'; shutil.rmtree(r, ignore_errors=True); shutil.copytree(FW + 'root', r, symlinks=True); edit(r)
    subprocess.run(['mksquashfs', r, FW + out, '-comp', 'xz', '-b', '1M', '-no-xattrs', '-noappend', '-all-root', '-quiet', '-no-progress'], check=True, stdout=subprocess.DEVNULL); shutil.rmtree(r)
def test_slot():
    """slot image with the memcat helper, rebuilt when the firmware changed; returns its path for fresh()"""
    out = FW + 'test-slot.ubi'
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(FW + 'root.sqfs'):
        cc = glob.glob(H3 + '/../sdk/staging_dir/toolchain*/bin/aarch64-openwrt-linux-gcc')[0]
        def edit(r): subprocess.run([cc, '-O1', '-static', '-o', r + '/usr/bin/memcat', H3 + '/memcat.c'], check=True, env=dict(os.environ, STAGING_DIR=H3 + '/../sdk/staging_dir'))
        squash(edit, 'root-memcat.sqfs'); subprocess.run(['python3', 'pack.py', 'slot', out, 'out/uboot2.itb', 'out/linux.itb', FW + 'root-memcat.sqfs'], check=True, cwd=H2, stdout=subprocess.DEVNULL)
    return '../../fw/out/test-slot.ubi'
# the emulator has no network: a confirmed neighbour entry stands for an answer (it expires after about 30 s)
ANSWER = 'ip link show t0 > /dev/null 2>&1 || ip link add t0 type bridge; ip link set t0 up; ip neigh replace 192.0.2.7 lladdr 02:00:00:00:00:07 nud reachable dev t0'
AD = 0x78000000
def put(e, f, name):
    """fetch a file which the emulator placed in RAM above the memory given to the kernel (mem=896M)"""
    sh(e, 'memcat %#x %d > /tmp/%s' % (AD, os.path.getsize(f), name), 300)
    return subprocess.run(['sha256sum', f], capture_output=True, text=True).stdout[:16] in sh(e, 'sha256sum /tmp/%s' % name, 100)

import threading, atexit
def watch(e, name):
    """keep the console log on disk"""
    f = lambda: open(FW + name, 'w').write(e.log)
    def loop():
        while e.p.poll() is None: f(); time.sleep(3)
        f()
    threading.Thread(target=loop, daemon=True).start(); atexit.register(f)
