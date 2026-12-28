"""The address of br-lan stays when the bridge is made anew while Wi-Fi is on, for a new configuration and for one kept from an older version.
In the virtual machine; the update from the recovery page, which keeps the overlay, in the BE85 emulator."""
from vm import *; from t_wifi import setup, CFG
UNIT, OWN = 'bc:07:1d:00:00:68', '02:00:00:00:00:0'; DEV = 'network.@device[0]'; S = '91_be85_bridge'
br = lambda e: sh(e, 'cd /sys/class/net/br-lan; echo $(cat ifindex address; ls brif)').split()
def restart(e, name, want):
    """a change of the LAN that nobody has loaded yet, then a new Wi-Fi channel: 'wifi reload' loads both"""
    a = br(e); sh(e, 'uci set network.lan.netmask=255.255.$(($(uci get network.lan.netmask | cut -d. -f3) ^ 1)).0; uci commit network', 60)
    sh(e, 'uci set wireless.radio2.channel=$(($(uci get wireless.radio2.channel) ^ 32)); uci commit wireless; wifi reload; sleep 40', 100); b = br(e)
    ok(name, a[0] != b[0] and b[1] == want and sum(p.startswith('ath') for p in b) == 4, (a, b))
def pin(e): return sh(e, 'for k in 1 2; do (cd /rom/etc/uci-defaults; . ./%s); done; uci changes network; uci get %s.macaddr' % (S, DEV))       # as at a start; the second time changes nothing
def machine():
    e = setup(); [sh(e, l, 100) for l in CFG.strip().split('\n')]; sh(e, 'sleep 35', 100)
    ok('new configuration: the bridge has the address of the unit', sh(e, 'uci get %s.macaddr' % DEV) == UNIT == br(e)[1], br(e))
    a = br(e); sh(e, 'uci set wireless.radio2.channel=5; uci commit wireless; wifi reload; sleep 40', 100); b = br(e); ok('a new channel alone does not touch the bridge', a[:2] == b[:2], (a, b))
    restart(e, 'LAN and channel changed: new bridge, same address', UNIT)
    # settings of an older version
    ath = sh(e, 'cat /sys/class/net/ath0/address'); sh(e, 'uci delete %s.macaddr; uci commit network' % DEV); restart(e, 'without the option the bridge takes the address of ath0', ath)
    ok('kept settings get the option', pin(e) == UNIT); restart(e, 'and the bridge its address back', UNIT)
    sh(e, 'uci set %s.macaddr=%s1' % (DEV, OWN)); ok('an address set by the user stays', pin(e).split()[-1] == OWN + '1')
    sh(e, 'uci delete %s.macaddr; uci set network.@device[1].macaddr=%s2; uci commit network' % (DEV, OWN)); ok('an address set for the first port counts', pin(e) == OWN + '2')
    e.kill()
def recovery():
    """a system of the version before, a start, then the package of this one from the boot loader"""
    def old(r): os.unlink(r + '/etc/uci-defaults/' + S)
    squash(old, 'root-old.sqfs'); subprocess.run(['python3', 'pack.py', 'slot', FW + 'old-slot.ubi', 'out/uboot2.itb', 'out/linux.itb', FW + 'root-old.sqfs'], check=True, cwd=H2, stdout=subprocess.DEVNULL)
    subprocess.run(['python3', 'pack.py', 'package', FW + 'new.itb', 'out/linux.itb', FW + 'root.sqfs', '', 'NEW'], check=True, cwd=H2, stdout=subprocess.DEVNULL)
    img = fresh('br', '../../fw/out/old-slot.ubi'); e = Emu(img, 'br'); watch(e, 'bridge.log'); booted(login(e))
    sh(e, 'until [ "$(readlink /overlay/.fs_state)" = 2 ]; do sleep 2; done', 300)        # an overlay without this mark is emptied at the next start
    Q = '[ "$(uci -q get %s.macaddr)" = "$(cat /tmp/sysinfo/be85_mac)" ] && echo pinned; uci get system.@system[0].hostname; ls /overlay/upper/etc/uci-defaults | grep be85' % DEV
    a = sh(e, 'uci set system.@system[0].hostname=KEEPME; uci commit; sync; ' + Q); e.kill()
    _, e = boot(img, 'br', '', keys='tpl', load=[(FW + 'new.itb', 0x60000000)]); o = cmd(e, 'be85 flash 60000000 %x' % os.path.getsize(FW + 'new.itb'), 300); e.kill()
    e = Emu(img, 'br'); watch(e, 'bridge.log'); booted(login(e)); b = sh(e, Q); e.kill()
    ok('update from the recovery page: overlay kept, option added', 'update complete' in o and a.split() == ['KEEPME', '90_be85'] and b.split() == ['pinned', 'KEEPME', '90_be85', S], (a.split(), b.split()))
if __name__ == '__main__': machine(); recovery(); os._exit(0)
