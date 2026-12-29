"""Drive the BE85 QEMU machine: console expect/send, monitor access, symbol lookup, NAND operation log."""
import fcntl, os, re, select, shutil, socket, subprocess, sys, time
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(H + '/../..')
QEMU = R + '/toolchains/qemu/build/qemu-system-aarch64'
MAC = re.compile(r'([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}')
MAX, FREE = int(os.environ.get('BE85_EMUS', 4)), 4096        # emulators of this tree at the same time, all scripts together; MB that must be available on the computer for one more
def running():
    n = 0
    for p in filter(str.isdigit, os.listdir('/proc')):
        try: c = open('/proc/%s/cmdline' % p, 'rb').read().split(b'\0'); n += c[3 if c[0] == b'setpriv' and len(c) > 3 else 0] == QEMU.encode()
        except OSError: pass
    return n
def launch(a):
    """start an emulator when there is room for it; it ends with the script"""
    with open('/tmp/be85-emu-%d.lock' % os.getuid(), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        while running() >= MAX or int(re.search(r'MemAvailable: *(\d+)', open('/proc/meminfo').read())[1]) < FREE << 10: time.sleep(3)
        return subprocess.Popen(['setpriv', '--pdeathsig', 'KILL', *a], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
class Emu:
    def __init__(self, nand, name='t', reboot=False, icount=5, load=(), net=None, **opt):
        self.name = name; self.d = H + '/run/' + name; os.makedirs(self.d, exist_ok=True)
        self.ops = self.d + '/ops.log'; mon = self.d + '/mon.sock'
        if os.path.exists(mon): os.unlink(mon)
        m = 'be85,nand=%s,nand-log=%s' % (nand, self.ops) + ''.join(',%s=%s' % (k.replace('_', '-'), v) for k, v in opt.items())
        a = [QEMU, '-M', m, '-bios', H + '/machine/monitor.bin', '-display', 'none', '-monitor', 'unix:%s,server,nowait' % mon, '-serial', 'stdio']
        if not reboot: a.append('-no-reboot')
        if icount is not None: a += ['-icount', 'shift=%d,sleep=off' % icount]      # delay loops cost instructions, not real time
        if net: a += net.args(); a[2] += ',netdev=n0'
        for f, ad in load: a += ['-device', 'loader,file=%s,addr=%#x,force-raw=on' % (f, ad)]      # files placed in RAM (not below 0x50000000, that area is cleared at reset)
        self.p = launch(a)
        self.buf = ''; self.log = ''; self.pos = 0; self.monp = mon; self.t0 = time.time()
    def pump(self, t):
        r, _, _ = select.select([self.p.stdout], [], [], t)
        if r:
            b = os.read(self.p.stdout.fileno(), 65536)
            if not b: return False
            self.log += b.decode('latin1').replace('\r', '')
        return True
    def expect(self, pats, t=60):
        """wait for the first of several regexes; returns (index, match) or raises"""
        if isinstance(pats, str): pats = [pats]
        end = time.time() + t
        while True:
            best = None
            for i, x in enumerate(pats):
                m = re.compile(x, re.M).search(self.log, self.pos)
                if m and (best is None or m.start() < best[1].start()): best = (i, m)
            if best: self.pos = best[1].end(); return best
            if time.time() > end: raise TimeoutError('no %r within %ds; last output:\n%s' % (pats, t, self.tail()))
            if not self.pump(0.2): 
                self.p.wait(); raise EOFError('emulator ended, rc=%s, waiting for %r; last output:\n%s' % (self.p.returncode, pats, self.tail()))
    def send(self, s): self.p.stdin.write(s.encode()); self.p.stdin.flush()
    def cmd(self, s, prompt=r'^IPQ9574# ', t=60):
        """run a U-Boot command, return its output"""
        self.pos = len(self.log); st = self.pos
        self.send(s + '\n'); self.expect(re.escape(s[-20:]), t); a = self.pos; _, m = self.expect(prompt, t)
        return self.log[a:m.start()]
    def wait(self, t=60):
        end = time.time() + t
        while time.time() < end and self.pump(0.2): pass
        try: return self.p.wait(1)
        except subprocess.TimeoutExpired: return None
    def tail(self, n=1500): return MAC.sub('<MAC>', self.log[-n:])
    def mon(self, c, t=1.0):
        s = socket.socket(socket.AF_UNIX); s.connect(self.monp); s.settimeout(t); o = b''
        s.sendall(c.encode() + b'\n')
        try:
            while True:
                x = s.recv(65536)
                if not x: break
                o += x
        except socket.timeout: pass
        s.close(); return o.decode('latin1').replace('\r', '')
    def pc(self):
        o = self.mon('info registers'); m = re.search(r'R15=([0-9a-f]+)|PC=([0-9a-f]+)', o); return int(m.group(1) or m.group(2), 16)
    def kill(self):
        if self.p.poll() is None: self.p.kill()
        self.p.wait(); self.pump(0)
    def nand_ops(self):
        """[(op, page, cw)] since power-on"""
        out = []
        for l in open(self.ops):
            f = l.split()
            if f and f[0] in 'EP' and len(f) == 3: out.append((f[0], int(f[1]), int(f[2])))
        return out
    def touched_blocks(self): return sorted({p // 64 for _, p, _ in self.nand_ops()})
def syms(elf, px=R + '/toolchains/openwrt-19.07.10-arm-gcc7.5/staging_dir/toolchain-arm_cortex-a7+neon-vfpv4_gcc-7.5.0_musl_eabi/bin/arm-openwrt-linux-muslgnueabi-'):
    t = []
    for l in subprocess.run([px + 'nm', '-n', elf], capture_output=True, text=True, env=dict(os.environ, STAGING_DIR='/tmp')).stdout.splitlines():
        f = l.split()
        if len(f) == 3 and f[1] in 'tTwW': t.append((int(f[0], 16), f[2]))
    return t
def lookup(t, a):
    r = '?'
    for x, n in t:
        if x > a: break
        r = '%s+%#x' % (n, a - x)
    return r
def backtrace(e, t, words=96):
    """rough AArch32 backtrace: every stack word that points into U-Boot text"""
    o = e.mon('info registers'); g = {int(a): int(b, 16) for a, b in re.findall(r'R(\d\d)=([0-9a-f]{8})', o)}
    r = ['pc ' + lookup(t, g[15]), 'lr ' + lookup(t, g[14])]
    m = e.mon('x /%dwx %#x' % (words, g[13]))
    for w in re.findall(r'0x([0-9a-f]{8})(?=\s|$)', m):
        w = int(w, 16)
        if t[0][0] < w < t[-1][0] and w & 1: r.append(lookup(t, w))
    return r
def smcs(e, n=12):
    c = int(re.search(r': 0x([0-9a-f]+)', e.mon('x /1wx 0x4a610000')).group(1), 16); out = []
    for i in range(max(1, c - n + 1), c + 1):
        m = e.mon('x /4wx %#x' % (0x4a610000 + 16 * (i & 255))); out.append(re.findall(r'0x([0-9a-f]{8})(?=\s|$)', m))
    return c, out
