"""Network side of the emulated unit: a container with tap0 in its own network namespace, next to it a browser, curl, DHCP client and server."""
from emu import *
IMG, OWRT = 'be85/browser', 'be85/owrt-x86:23.05.5'
def sh(*a, **k): return subprocess.run(a, capture_output=True, text=True, **k)
class Net:
    def __init__(self, name, loss=0, ip=None):
        self.name = name; self.c = 'be85net-' + name; self.d = H + '/run/' + name; os.makedirs(self.d, exist_ok=True)
        sh('docker', 'rm', '-f', self.c)
        r = sh('docker', 'run', '-d', '--name', self.c, '--network', 'none', '--cap-add', 'NET_ADMIN', '--device', '/dev/net/tun', '--ipc', 'host', '-v', self.d + ':/n', '-v', H + '/netbridge.py:/b.py:ro',
               IMG, 'python3', '/b.py', '/n', str(loss))
        assert r.returncode == 0, r.stderr
        for _ in range(100):
            if 'ready' in sh('docker', 'logs', self.c).stdout: break
            time.sleep(0.1)
        self.ow('ip link set tap0 up' + (' && ip addr add %s dev tap0' % ip if ip else ''))
    def args(self):
        a = self.d + '/net.a'
        if os.path.exists(a): os.unlink(a)
        return ['-netdev', 'dgram,id=n0,local.type=unix,local.path=%s,remote.type=unix,remote.path=%s' % (a, self.d + '/net.b')]
    def ow(self, cmd, t=120):                     # busybox tools of OpenWrt in the same network namespace
        r = sh('docker', 'run', '--rm', '--network', 'container:' + self.c, '--cap-add', 'NET_ADMIN', '--cap-add', 'NET_RAW', OWRT, 'sh', '-c', cmd, timeout=t); return r.stdout + r.stderr
    def ex(self, *a, t=300, inp=None): return subprocess.run(['docker', 'exec', '-i', self.c, *a], capture_output=True, timeout=t, input=inp)
    def curl(self, *a, t=300): r = self.ex('curl', '-sS', '-m', str(t), *a, t=t + 20); return r.stdout, r.stderr.decode()
    def close(self): sh('docker', 'rm', '-f', self.c)
