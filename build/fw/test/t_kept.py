"""Update from the recovery page over older versions: the new system has the saved settings, like after "sysupgrade", and nothing else of the old overlay.
usage: t_kept.py [-n NEW.itb] CHAIN...    CHAIN = older packages (be85-openwrt.itb), oldest first, with commas between them; each one runs and gets used,
                                         with "light:" before it nearly all changed files are those that the systems change themselves
       t_kept.py [-n NEW.itb] cut OLD.itb [POINTS]    power cuts at the first start, while the settings are taken over
Up to 20261229 the overlay stayed as it was.  A second one of these versions in a chain finds wrong or unreadable files (see 79_be85_update) and may not
even finish its start, the update has to repair that too."""
from fwlib import *; from t_web import Web; from concurrent.futures import ThreadPoolExecutor; from collections import Counter
CONF = 'network system dropbear firewall dhcp'.split(); RULE = r'printf "\nconfig rule\n\toption name KEEP\n\toption src lan\n\toption proto tcp\n\toption dest_port 4242\n\toption target ACCEPT\n" >> /etc/config/firewall'
TAKE = '- new system, taking over the settings -'
clean = lambda s: '\n'.join(l for l in re.sub(r'\x1b\[[0-9;]*m|fan (zero|one|two|three) *\n?', '', s).split('\n') if l.strip())      # the fan control writes to the console, also in the middle of a line
run = lambda e, c, t=300: clean(sh(e, c, t))
def start(img, name): return booted(login(Emu(img, name)))
def flash(img, name, pkg):
    _, e = boot(img, name, '', keys='tpl', load=[(pkg, 0x60000000)]); o = cmd(e, 'be85 flash 60000000 %x' % os.path.getsize(pkg), 300); e.kill(); assert 'update complete' in o, o[-500:]
def page(img, name, pkg):
    w = Web(img, name); r = w.post('upload', open(pkg, 'rb').read()); s = w.install() if r.get('ok') else r; w.close(); assert s and s[-1][0] == 'done', (r, s)
# every file of the overlay and of the image, as the system shows it, against the original
CHECK = ['cd /overlay/upper; find . -type f | while read -r f; do cmp -s "$f" "/$f" || echo "BAD $f"; done',
         'cd /rom; find . -type f ! -path ./rom/note | while read -r f; do [ -e "/overlay/upper/$f" ] || cmp -s "$f" "/$f" || echo "BAD $f"; done; cd /']
# files that the user or a package adds: on a list of files to keep, or not
OWN = ['echo /root/mine.txt >> /etc/sysupgrade.conf; echo mine > /root/mine.txt; echo other > /root/other.txt; echo other > /etc/not-kept',
       'mkdir -p /opt/pkg; echo a > /opt/pkg/a.conf; echo b > /opt/pkg/b.bin; echo "/opt/pkg/*.conf" > /lib/upgrade/keep.d/pkg; echo r > /etc/pkg.rc; echo /etc/pkg.rc > /usr/lib/opkg/info/pkg.conffiles',
       'cp /lib/upgrade/platform.sh /tmp/p; echo "# old" >> /tmp/p; cat /tmp/p > /lib/upgrade/platform.sh; ln -s /root/mine.txt /etc/config/link; sync',
       # a service that the next image brings itself, put there by hand: the one of the image has to win, its setting stays
       r'mkdir -p /usr/libexec/be85; printf "#!/bin/sh\nsleep 9999\n" > /usr/libexec/be85/radio24; printf "#!/bin/sh /etc/rc.common\nSTART=31\n# old\n" > /etc/init.d/be85-radio24; chmod 755 /usr/libexec/be85/radio24 /etc/init.d/be85-radio24; /etc/init.d/be85-radio24 enable; uci set be85.radio.mend24_hosts="192.0.2.1 192.0.2.2"; uci commit be85; sync',
       # a second network on a VLAN with a Wi-Fi of its own
       r"touch /etc/config/wireless; printf 'set network.dev20=device\nset network.dev20.name=br-test20\nset network.dev20.type=bridge\nadd_list network.dev20.ports=eth0.20\nset network.test20=interface\nset network.test20.device=br-test20\nset network.test20.proto=none\n' | uci batch",
       r"printf 'set wireless.test20=wifi-iface\nset wireless.test20.device=radio0\nset wireless.test20.network=test20\nset wireless.test20.mode=ap\nset wireless.test20.ssid=TEST-20\nset wireless.test20.encryption=sae\nset wireless.test20.key=test-only-20\n' | uci batch; uci commit network; uci commit wireless; sync"]
KEPT, GONE = '/root/mine.txt /opt/pkg/a.conf /etc/pkg.rc /etc/config/link /etc/sysupgrade.conf'.split(), '/root/other.txt /etc/not-kept /opt/pkg/b.bin /overlay/upper/lib/upgrade/platform.sh /overlay/upper/usr/libexec/be85/radio24 /overlay/upper/etc/init.d/be85-radio24 /etc/passwd-'.split()
NET = r"uci show network | grep -v 'device\[0\].macaddr'; uci show dhcp.lan; uci -q get dhcp.lan.ignore; uci show wireless"
def use(e, first, light):
    if first:
        run(e, 'until [ "$(readlink /overlay/.fs_state)" = 2 ]; do sleep 2; done')        # an overlay without this mark is emptied at the next start
        run(e, '(echo test-only; sleep 1; echo test-only) | passwd root'); run(e, 'uci set system.@system[0].hostname=KEEPME; uci commit'); run(e, RULE); [run(e, c) for c in OWN]
    if not light: run(e, 'for f in /etc/config/* /etc/hosts /etc/group /etc/profile /etc/rc.local /lib/upgrade/platform.sh /lib/upgrade/keep.d/* /etc/init.d/firewall; do chmod u+w $f; done 2> /dev/null; sync')
    return {'hash': run(e, 'sha256sum < /etc/shadow'), 'net': run(e, NET)}
def state(e, name, was):
    for order in ('', ', overlay looked up first'):
        if order: run(e, 'sync; echo 3 > /proc/sys/vm/drop_caches; (cd /overlay/upper; find . -type f | while read -r f; do ls -l "/$f"; done) > /dev/null 2>&1')
        bad = [b for c in CHECK for b in run(e, c, 1500).split('\n') if b]; ok('%s: every file readable, with its own content%s' % (name, order), not bad, bad[:12])
    r = run(e, 'grep -c KEEP /etc/config/firewall; iptables -S | grep -c 4242; iptables -S | wc -l; iptables -S | head -n1; uci -q get firewall.miniupnpd').split('\n'); ok(name + ': firewall loaded, with the added rule and the one for UPnP', r[0] == '1' and r[1] != '0' and int(r[2]) > 20 and r[3:] == ['-P INPUT DROP', 'include'], r)
    r = run(e, 'sysupgrade -b /tmp/b.tgz; echo rc=$?; tar tzf /tmp/b.tgz'); miss = [f for f in ['etc/config/' + c for c in CONF] + ['etc/passwd', 'etc/shadow', 'etc/group'] if f not in r.split()]; ok(name + ': backup complete', 'rc=0' in r and not miss, miss)
    r = run(e, 'uci get system.@system[0].hostname; sha256sum < /etc/shadow; pidof dropbear > /dev/null && echo ssh; dmesg | grep -c overlayfs:').split('\n'); ok(name + ': host name and password kept, no complaint of overlayfs', r == ['KEEPME', was['hash'], 'ssh', '0'], r)
    r = run(e, NET); ok(name + ': network with the VLAN, Wi-Fi and DHCP server as before', r == was['net'] and 'br-test20' in r and 'TEST-20' in r, sorted(set(r.split('\n')) ^ set(was['net'].split('\n'))))
    r = run(e, 'uci get be85.radio.mend24_hosts; /etc/init.d/be85-radio24 running && echo runs; p=$(pgrep -f libexec/be85/radio24 | head -n1); tr "\\0" "\\n" < /proc/$p/environ | grep HOSTS; ls /etc/rc.d | grep radio24; pgrep -P 1 -f libexec/be85/radio24 | wc -l; cmp /usr/libexec/be85/radio24 /rom/usr/libexec/be85/radio24 && cmp /etc/init.d/be85-radio24 /rom/etc/init.d/be85-radio24 && echo of-the-image').split('\n')
    ok(name + ': service for 2.4 GHz of the image runs with the saved setting', r == ['192.0.2.1 192.0.2.2', 'runs', 'HOSTS=192.0.2.1 192.0.2.2', 'S31be85-radio24', '1', 'of-the-image'], r)
    left(e, name)
def left(e, name):
    r = run(e, 'for f in %s; do [ -e $f ] && echo $f; done; ls /overlay' % ' '.join(KEPT + GONE)).split(); ok(name + ': files on a list kept, the others gone', r == KEPT + ['upper', 'work'], sorted(set(r) ^ set(KEPT + ['upper', 'work'])))
def one(a):
    k, chain, new, light = a; name = 'kept-%d' % k; img = fresh(name, '../../fw/out/be85-slot.ubi'); title = ' -> '.join(chain) + (', light' if light else '')
    try:
        for i, p in enumerate(chain.values()):
            flash(img, name, p); e = Emu(img, name)
            try: booted(login(e), 600)
            except TimeoutError:
                if i == 0: raise
                print('%s: %s does not finish its start' % (title, list(chain)[i]), flush=True); e.kill(); continue
            was = use(e, i == 0, light); run(e, 'sync'); e.kill()
        page(img, name, new); e = start(img, name); ok(title + ': settings taken over', e.log.count(TAKE) == 1 and '- config restore -' in e.log); state(e, title + ', first start', was); v = run(e, 'cat /etc/be85-version; echo x > /etc/later; sync'); e.kill()
        e = start(img, name); ok(title + ': only once', TAKE not in e.log and run(e, 'cat /etc/later') == 'x'); state(e, title + ', second start', was)
        r = run(e, 'uci delete be85.radio.mend24_hosts; uci commit be85; /etc/init.d/be85-radio24 restart; sleep 5; /etc/init.d/be85-radio24 running && echo runs; pgrep -P 1 -f libexec/be85/radio24 | wc -l').split('\n'); ok(title + ': the service runs without that setting, too', r == ['runs', '1'], r); print('%s: runs %s' % (title, v), flush=True); e.kill()
    except Exception as x: ok(title, False, repr(x)[-600:])
    finally: os.path.exists(img) and os.unlink(img)
def cuts(new, old, pts):
    """k: flash operation after the message at which the power fails, 0 = never.  The next start has to end with the same system and the same settings"""
    src = fresh('kept-cut', '../../fw/out/be85-slot.ubi'); flash(src, 'kept-cut', old); e = start(src, 'kept-cut'); was = use(e, True, True); run(e, 'sync'); e.kill(); flash(src, 'kept-cut', new)
    def one(k):
        name = 'kept-cut-%d' % k; img = H + '/run/%s.nand' % name; shutil.copyfile(src, img)
        try:
            e = Emu(img, name); e.expect(re.escape(TAKE), 300); a = len(e.nand_ops())
            if k: e.mon('qom-set /machine powercut %d' % (a + k))
            try: e.expect('Please press Enter to activate', 400); cut = False
            except EOFError: cut = True
            n = len(e.nand_ops()) - a; e.kill()
            if not k: return n
            e = start(img, name); r = run(e, 'cat /etc/be85-version; uci get system.@system[0].hostname; sha256sum < /etc/shadow; grep -c KEEP /etc/config/firewall; for f in %s; do [ -e $f ] && echo $f; done; ls /overlay' % ' '.join(KEPT + GONE)).split('\n'); again = TAKE in e.log; e.kill()
            good = r[1:] == ['KEEPME', was['hash'], '1'] + KEPT + ['upper', 'work']; return '%s, power cut %s, settings taken over %s' % ('OK' if good else 'WRONG ' + repr(r), 'happened' if cut else 'did not happen', 'again' if again else 'before')
        except Exception as x: return 'ERROR ' + repr(x)[-300:]
        finally: os.path.exists(img) and os.unlink(img)
    n = one(0); print('flash operations until the console: %s' % n, flush=True); ks = sorted({max(1, round(n * i / pts)) for i in range(pts + 1)})
    with ThreadPoolExecutor(4) as ex: R = list(ex.map(one, ks))
    for k, r in zip(ks, R): print('  cut at %4d -> %s' % (k, r))
    ok('every power cut leaves the new system with all settings', all(r.startswith('OK') for r in R), dict(Counter(R))); os.unlink(src)
if __name__ == '__main__':
    a = sys.argv[1:]; new = os.path.abspath(a[1]) if a[0] == '-n' else FW + 'be85-openwrt.itb'; a = a[2:] if a[0] == '-n' else a
    if a[0] == 'cut': cuts(new, os.path.abspath(a[1]), int(a[2]) if len(a) > 2 else 16); os._exit(0)
    label = lambda p: (lambda d, f: f[5:-4] if f != 'be85-openwrt.itb' else d if re.match('20', d) else 'package')(os.path.basename(os.path.dirname(os.path.abspath(p))), os.path.basename(p))
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, [(k + os.getpid() * 100, {label(p): os.path.abspath(p) for p in c.removeprefix('light:').split(',')}, new, c.startswith('light:')) for k, c in enumerate(a)]))
    os._exit(0)
