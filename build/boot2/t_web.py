"""Recovery web page over the emulated network card: requests, upload in any segmentation, flash, backup, DHCP, cable, packet loss."""
from t_flash import *; import json, net
B = 'http://192.168.0.1'; X = ['-H', 'X-BE85: 1']; RAWPY = r'''
import socket, sys, time
def talk(chunks, delay=0.0, half=False, t=20):
    s = socket.create_connection(('192.168.0.1', 80), 10); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); s.settimeout(t)
    try:
        for c in chunks: s.sendall(c); time.sleep(delay)
        if half: s.shutdown(socket.SHUT_WR)
    except OSError as e: print('send', e)
    r = b''
    try:
        while True:
            x = s.recv(65536)
            if not x: break
            r += x
    except OSError as e: r += b' [%s]' % str(e).encode()
    s.close(); return r
'''
class Web:
    def __init__(self, img, name, loss=0, ip='192.168.0.100/24', wait=True, cut=False, nt=None, **o):
        self.n = nt or net.Net(name, loss, ip); o.setdefault('buttons', 'wps'); o.setdefault('button_ms', 600000)
        self.e = Emu(img, name, icount=None, net=self.n, **o)
        if cut: time.sleep(0.5); self.e.mon('set_link nic0 off')
        self.e.expect('web server on', 120)
        if wait: self.e.expect('port 6 connected', 60); time.sleep(1); self.e.expect('no other DHCP server|DHCP server .* found', 60)
    def get(self, p, *a, t=60): o, x = self.n.curl(*a, B + p, t=t); return o or x.encode()
    def post(self, p, body=b'', t=120, *a): r = self.n.ex('curl', '-sS', '-m', str(t), *X, *a, '--data-binary', '@-', B + '/api/' + p, inp=body, t=t + 20); return self.js(r.stdout or r.stderr)
    @staticmethod
    def js(b):
        try: return json.loads(b)
        except ValueError: return {'ok': 0, 'raw': b[-300:]}
    def st(self): return self.js(self.get('/api/status', t=10))
    def flash(self, f, t=120):
        r = self.post('upload', open(O + f, 'rb').read()); return r if not r.get('ok') else self.install(t)
    def install(self, t=120):
        r = self.post('flash'); seen = []; end = time.time() + t
        while r.get('ok') and time.time() < end:
            s = self.st(); seen.append((s.get('state'), s.get('done', 0), s.get('total', 1)))
            if s.get('state') in ('done', 'failed'): break
            time.sleep(0.3)
        return seen
    def py(self, code, t=120): r = self.n.ex('python3', '-c', RAWPY + code, t=t); return (r.stdout + r.stderr).decode('latin1')
    def close(self): self.e.pump(0.2); self.e.kill(); self.n.close()
def basics():
    img = fresh('wa'); w = Web(img, 'wa'); n0 = len(w.e.nand_ops())
    p = w.get('/', '--compressed'); ok('page', p.count(b'</html>') == 1 and p == b'\n'.join(l.strip() for l in open(H2 + '/../uboot/web/html/index.html', 'rb').read().splitlines()), len(p))
    s = w.st(); ok('status', s.get('state') == 'idle' and s.get('ports') == [0, 0, 0, 0, 0, 10000] and s.get('dhcp') == 'on', s)
    P = w.js(w.get('/api/parts')); pt = {x['name']: x for x in P['parts']}; ok('partition table', pt['rootfs']['start'] == N.SLOT[0] and pt['rootfs_1']['start'] == N.SLOT[1] and pt['rootfs']['size'] == N.SLOTSZ, len(pt))
    c = lambda *a: w.n.ex('curl', '-s', '-m', '20', '-o', '/dev/null', '-w', '%{http_code}', *a).stdout.decode()
    r = [c(B + '/nothing'), c('-X', 'POST', B + '/api/restart'), c('-X', 'POST', '-d', 'x' * 100000, B + '/api/upload'), c('-H', 'Host: evil.example', B + '/api/status'), c('-X', 'PUT', B + '/'), c(*X, '-X', 'POST', B + '/api/flash'),
         c(*X, '-d', 'x' * 5000, B + '/api/cmd'), c(*X, '-H', 'Content-Length: 99999999', '-X', 'POST', '-m', '3', B + '/api/upload')]
    ok('refused requests', r[:7] == ['404', '403', '403', '403', '405', '409', '413'], r)
    r = w.py(r"""
big = b'GET /api/status HTTP/1.1\r\nHost: 192.168.0.1\r\nCookie: ' + b'a=b; ' * 1800 + b'\r\n\r\n'
print(talk([big])[:15]); print(talk([b'GET / HTTP/1.1\r\nCookie: ' + b'x' * 20000 + b'\r\n\r\n'])[:12]); req = b'GET /api/status HTTP/1.1\r\nHost: 192.168.0.1\r\n\r\n'
print(talk([req[i:i+1] for i in range(len(req))], 0.002)[:15]); print(talk([req], half=True)[:15]); print(talk([b'\0\1\2garbage\r\n\r\n'])[:12]); print(talk([b'POST /api/cmd HTTP/1.1\r\nX-BE85: 1\r\nContent-Length: -5\r\n\r\nabc'])[:12])
c = [socket.create_connection(('192.168.0.1', 80), 5) for _ in range(40)]; time.sleep(0.5); print(talk([req])[:15]); [s.close() for s in c]
""")
    ok('odd requests', r.count('HTTP/1.1 200 OK') == 4 and 'HTTP/1.1 431' in r and 'HTTP/1.1 400' in r and 'Traceback' not in r, r.split('\n'))
    ok('nothing written so far', len(w.e.nand_ops()) == n0)
    # upload: head and body in the same packet, body one byte at a time at the start, broken uploads, wrong files
    f = open(O + 'fw-B.itb', 'rb').read(); w.n.ex('sh', '-c', 'cat > /tmp/f', inp=f)
    r = w.py(r"""
f = open('/tmp/f', 'rb').read(); h = b'POST /api/upload HTTP/1.1\r\nHost: 192.168.0.1\r\nX-BE85: 1\r\nContent-Length: %d\r\n\r\n' % len(f)
for name, ch, d in (('joined', [h + f], 0), ('head apart', [h, f], 0.3), ('split head', [h[:20], h[20:-2], h[-2:] + f[:1]] + [f[i:i+1] for i in range(1, 60)] + [f[60:]], 0.003), ('odd pieces', [h + f[:333]] + [f[i:i+77777] for i in range(333, len(f), 77777)], 0.001)):
    r = talk(ch, d); print(name, b'"ok":1' in r and b'BE85 system B' in r, r[-60:] if b'"ok":1' not in r else '')
s = socket.create_connection(('192.168.0.1', 80), 5); s.sendall(h + f[:1000000]); time.sleep(0.5); s.close(); time.sleep(0.5); print(b'"state":"idle"' in talk([b'GET /api/status HTTP/1.1\r\n\r\n']))
s = socket.create_connection(('192.168.0.1', 80), 5); s.sendall(h + f[:500000]); time.sleep(0.3); print(b'busy' in talk([h + f])); s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b'\1\0\0\0\0\0\0\0'); s.close()
""", 200)
    ok('upload in any segmentation', all('%s True' % k in r for k in ('joined', 'head apart', 'split head', 'odd pieces')) and r.count('\nTrue') == 2, r.split('\n'))
    bad = {}
    for b in ('truncated', 'bitflip', 'junk', 'otherboard', 'nosha256', 'gzip'): x = w.post('upload', open(O + 'bad-%s.itb' % b, 'rb').read()); bad[b] = x.get('why'), w.st().get('state'), w.post('flash').get('why')
    ok('wrong files', all(v == ('package', 'idle', 'no package') for v in bad.values()), bad); ok('still nothing written', len(w.e.nand_ops()) == n0)
    # information, console, settings
    i = w.post('info'); ok('information', i.get('slot') == 1 and i.get('other') == 'stock' and i.get('system') == 1 and [v['name'] for v in i['slots'][1]['volumes']][:3] == ['kernel', 'linux', 'ubi_rootfs'], str(i)[:200])
    w.post('cmd', b'be85 status'); time.sleep(1.5); g = w.get('/api/log?since=0'); ok('console', b'be85-boot2# be85 status' in g and b'usable system: yes' in g and b'machid: 8050301' in g, (len(g), g[:200], g[-200:]))
    w.post('cmd', b'sleep 60'); time.sleep(1); b1 = w.st(), w.post('cmd', b'help'); w.post('stop'); time.sleep(1); b2 = w.st(); ok('stop a command', b1[0].get('busy') == 1 and b1[1].get('why') == 'busy' and b2.get('busy') == 0, (b1[0].get('busy'), b1[1], b2.get('busy')))
    w.post('cmd', b'tftpboot 0x44000000 x'); time.sleep(1); ok('network commands do not kill the page', w.st().get('state') == 'idle' and b'is using the network' in w.get('/api/log?since=0'))
    a = w.post('set', b'boot_once=stock'), w.post('set', b'x y=1'), w.post('info').get('settings'); w.post('set', b'boot_once='); a += (w.post('info').get('settings'),); ok('settings', a[0].get('ok') == 1 and not a[1].get('ok') and a[2] == ['boot_once=stock'] and a[3] == [], a)
    # flash, then the unit restarts by itself
    r = w.flash('fw-B.itb'); s = state(img); d = [x[1] for x in r if x[0] == 'writing']; ok('install', r[-1][0] == 'done' and s[:3] == ('B', True, True) and d == sorted(d), (r[-1:], len(r), s)); ok('only slot 1 written', not (blocks(w.e) - S1))
    try: rc = w.e.wait(40)
    except Exception as x: rc = x
    ok('restarts by itself', rc == 0, rc); w.close()
    _, e = boot(img, 'wa', 'REPORT version', 250); r = report(e, 60); ok('new system starts, overlay kept', get(r, 'version') == ['B'], (get(r, 'version'), get(r, 'boots-on-overlay'))); e.kill()
def backup():
    img = fresh('wb'); w = Web(img, 'wb'); raw = open(img, 'rb').read(); T = {}; n0 = len(w.e.nand_ops())      # the stock U-Boot itself writes a few pages at the first start of a new slot image
    def dl(q): t = time.time(); r = w.n.ex('sh', '-c', 'curl -sS -D /tmp/h -m 280 "%s/backup?%s" > /tmp/b; cat /tmp/b' % (B, q)); T[q] = time.time() - t; return r.stdout
    a = dl('part=rootfs_1'); ok('partition', a == N.read(img, N.SLOT[1], N.SLOTSZ), (len(a), '%.1f s' % T['part=rootfs_1']))
    a = dl('part=0%3AART'); P = {x['name']: x for x in w.js(w.get('/api/parts'))['parts']}['0:ART']; ok('partition with a colon', len(a) == P['size'] and a == N.read(img, P['start'], P['size']), w.n.ex('cat', '/tmp/h').stdout.decode().split('\r\n')[3])
    a = dl('part=full-flash&raw=1'); ok('whole chip, raw, equals the programmer image', a == raw, (len(a), len(raw), '%.1f s' % T['part=full-flash&raw=1']))
    ok('a backup writes nothing', len(w.e.nand_ops()) == n0); ok('unknown partition', b'partition' in dl('part=nothing')); g = w.get('/api/log?since=0').decode(); ok('no unreadable pages', len(re.findall(r'sent, 0 unreadable', g)) == 3, re.findall(r'be85: sent.*', g))
    # aborted download, second download, status while a backup runs
    p = subprocess.Popen(['docker', 'exec', w.n.c, 'curl', '-s', '--limit-rate', '3M', '-o', '/dev/null', B + '/backup?part=rootfs_1']); time.sleep(2); a = w.st().get('state'), w.get('/backup?part=0%3AART')[:60], w.post('info').get('why'); w.n.ex('pkill', 'curl'); p.wait(); time.sleep(1); b = w.post('info').get('ok')
    ok('backup in progress and aborted', a[0] == 'idle' and b'backup' in a[1] or b'busy' in a[1] and a[2] == 'backup' and b == 1, (a, b)); w.close()
def damaged():
    """unreadable page: the rest must still come"""
    img = fresh('wc'); pg = (N.SLOT[1] + 40 * 0x20000) // 2048 + 5
    with open(img, 'r+b') as f: f.seek(pg * 2112 + 100); f.write(b'\x55' * 40)
    w = Web(img, 'wc'); g = w.n.ex('curl', '-sS', B + '/backup?part=rootfs_1').stdout; o = (pg * 2048) - N.SLOT[1]; x = N.read(img, N.SLOT[1], N.SLOTSZ); x = x[:o] + b'\xff' * 2048 + x[o + 2048:]
    ok('one unreadable page', len(g) == len(x) and g == x, w.get('/api/log?since=0').decode().split('sent, ')[-1][:40]); w.close()
UD = 'cat > /tmp/s <<"X"\n#!/bin/sh\n[ "$1" = bound ] && echo "BOUND $ip $mask lease=$lease router=[$router] dns=[$dns] server=$serverid" && ip addr replace $ip/24 dev tap0\nX\nchmod +x /tmp/s; '
def dhcp():
    img = fresh('wd'); w = Web(img, 'wd', ip=None); r = w.n.ow(UD + 'udhcpc -i tap0 -f -q -n -t 8 -T 3 -s /tmp/s'); m = re.search(r'BOUND (\S+) (\S+) lease=(\d+) router=\[\] dns=\[\] server=192.168.0.1', r); ok('DHCP client gets an address', bool(m) and m.group(1).startswith('192.168.0.1'), r.strip().split('\n')[-3:])
    ok('page opens with it', w.st().get('state') == 'idle'); r2 = w.n.ow(UD + 'udhcpc -i tap0 -f -q -n -t 8 -T 3 -r %s -s /tmp/s' % (m.group(1) if m else '')); ok('same address again', bool(m) and 'BOUND ' + m.group(1) in r2, r2.strip().split('\n')[-2:])
    r3 = w.n.ow(UD + 'udhcpc -i tap0 -f -q -n -t 8 -T 3 -r 10.9.8.7 -s /tmp/s'); ok('address of another network is refused', 'BOUND 192.168.0.1' in r3, r3.strip().split('\n')[-3:]); w.close()
    # home network with its own DHCP server
    nt = net.Net('wd', ip='10.5.0.1/24'); srv = subprocess.Popen(['docker', 'run', '--rm', '--name', 'be85dhcp-wd', '--network', 'container:' + nt.c, '--cap-add', 'NET_ADMIN', '--cap-add', 'NET_RAW', net.OWRT, 'dnsmasq', '-k', '-p', '0', '-i', 'tap0', '-F', '10.5.0.50,10.5.0.99,1h', '-l', '/tmp/leases', '-x', '/tmp/pid'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
    w = Web(img, 'wd', nt=nt); nt.ow('ip addr add 192.168.0.100/24 dev tap0'); s = w.st(); ok('silent beside another DHCP server', s.get('dhcp') == '10.5.0.1', s.get('dhcp')); net.sh('docker', 'kill', 'be85dhcp-wd'); srv.wait()
    r = nt.ow(UD + 'udhcpc -i tap0 -f -q -n -t 5 -T 2 -s /tmp/s'); ok('stays silent', 'BOUND' not in r, r.strip().split('\n')[-1]); w.close()
def cable():
    img = fresh('we'); w = Web(img, 'we', wait=False, cut=True); time.sleep(3); w.e.pump(0.1); a = 'port 6 connected' in w.e.log; w.e.mon('set_link nic0 on'); w.e.expect('port 6 connected', 30); time.sleep(4); s = w.st(); ok('cable plugged in after the start', not a and s.get('state') == 'idle', s)
    f = open(O + 'fw-B.itb', 'rb').read(); w.n.ex('sh', '-c', 'cat > /tmp/f', inp=f); p = subprocess.Popen(['docker', 'exec', w.n.c, 'curl', '-sS', '--limit-rate', '2M', *X, '--data-binary', '@/tmp/f', B + '/api/upload'], stdout=subprocess.PIPE)
    time.sleep(1.2); w.e.mon('set_link nic0 off'); time.sleep(2.5); w.e.mon('set_link nic0 on'); o = p.communicate(timeout=120)[0]; ok('cable out for 2.5 s during an upload', b'"ok":1' in o, o[-80:]); r = w.install(); ok('and installed', r[-1][0] == 'done' and state(img)[:3] == ('B', True, True)); w.close()
def loss():
    img = fresh('wf'); w = Web(img, 'wf', loss=3); t = time.time(); r = w.flash('fw-B.itb', 300); ok('3 % packet loss in both directions: upload and install', r and r[-1][0] == 'done' and state(img)[:3] == ('B', True, True), (r[-1:], '%.0f s' % (time.time() - t))); w.close()
    img = fresh('wf'); w = Web(img, 'wf', loss=3); t = time.time(); a = w.n.ex('curl', '-sS', '-m', '250', B + '/backup?part=0%3AAPPSBL', t=280).stdout; P = {x['name']: x for x in w.js(w.get('/api/parts'))['parts']}['0:APPSBL']; ok('and a backup', a == N.read(img, P['start'], P['size']), (len(a), '%.0f s' % (time.time() - t))); w.close()
def big():
    """package that needs almost the whole slot; the page must stay alive while writing"""
    img = fresh('wg'); w = Web(img, 'wg'); t = time.time(); r = w.flash('fw-bigwipe.itb', 300); ok('40 MB package', r[-1][0] == 'done' and state(img)[0] == 'big' and len([x for x in r if x[0] == 'writing']) >= 5, (len(r), '%.0f s' % (time.time() - t))); w.close()
    img = fresh('wg'); w = Web(img, 'wg'); w.post('cmd', b'be85 wipe'); time.sleep(1); r = w.flash('fw-big.itb', 100); ok('package too large: nothing changed, page still usable', r[-1][0] == 'failed' and state(img)[0] == 'A' and w.flash('fw-B.itb')[-1][0] == 'done', r[-1:]); w.close()
def leave():
    """ways out of the page"""
    def page(img): _, e = boot(img, 'wi', '', keys='tpl'); cmd(e, 'be85 set boot_once recovery'); e.kill(); return Web(img, 'wi', reboot=True, buttons='none')
    img = fresh('wi'); w = page(img); w.post('cmd', b'be85 boot stock'); w.e.expect('booting the stock firmware in slot 0', 60); _, m = (w.e.expect('Jumping to AARCH64', 60), w.e.expect(r'Kernel command line: .*\n', 60))[1]; ok('start the stock firmware once from the terminal', 'ubi.mtd=rootfs ' in m.group(0)); w.close()
    e = Emu(img, 'wi'); e.expect('REPORT version', 250); ok('the next start is the own system again', True); e.kill()
    img = fresh('wi'); w = page(img); a = w.post('restart'); w.e.expect('be85: booting the system', 60); w.e.expect('REPORT version', 250); r = report(w.e, 60); ok('restart button', a.get('ok') == 1 and get(r, 'version') == ['A']); w.close()
    img = fresh('wi'); _, e = boot(img, 'wi', 'REPORT version', 250); report(e, 60); time.sleep(1); e.kill(); w = Web(img, 'wi'); a = w.post('wipe'); w.close(); _, e = boot(img, 'wi', 'REPORT version', 250); r = report(e, 60); ok('factory reset', a.get('ok') == 1 and get(r, 'boots-on-overlay') == ['1'], (a, get(r, 'boots-on-overlay'))); e.kill()
    # leave the page with Ctrl-C on the serial console, then start Linux with a network card that was in use
    img = fresh('wi'); n = net.Net('wi', ip='192.168.0.100/24'); e = Emu(img, 'wi', icount=None, net=n); e.expect('be85-boot2 \\('); e.expect('stop autoboot'); e.send('tpl'); e.expect('^' + P, 60); e.send('be85 recovery\n'); e.expect('port 6 connected', 60); time.sleep(1); n.curl(B + '/'); e.send('\x03'); e.expect('^' + P, 20)
    f = subprocess.Popen(['docker', 'exec', n.c, 'ping', '-f', '-b', '192.168.0.255'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); e.send('be85 boot system\n'); e.expect('REPORT version', 250); r = report(e, 60); ok('Ctrl-C, then start the system', get(r, 'version') == ['A']); f.kill(); e.kill(); n.close()
if __name__ == '__main__':
    for t in sys.argv[1:] or ('basics', 'backup', 'damaged', 'dhcp', 'cable', 'loss', 'big', 'leave'):
        try: globals()[t]()
        except Exception as x: import traceback; ok(t, False, traceback.format_exc()[-1500:]); subprocess.run('docker rm -f $(docker ps -aq --filter name=be85net-w) >/dev/null 2>&1; pkill -f "[r]un/w[a-g]/ops.log"', shell=True)
