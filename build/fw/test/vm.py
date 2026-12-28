"""Needs the image be85/qemu: ubuntu:24.04 with qemu-system-arm and ipxe-qemu.
Our root file system in a generic ARM virtual machine: OpenWrt's 5.15 kernel, network, and simulated radios (mac80211_hwsim).
The driver tools are replaced by shims, hostapd, wpa_supplicant, netifd, LuCI and the wireless handler are the real ones.
Radios: phy1-phy3 play wifi0-wifi2, phy0 stays free for a client.   python3 vm.py = start and keep running (LuCI on 127.0.0.1:8085)"""
from fwlib import *; import tarfile, stat
D = os.path.abspath(H3 + '/..'); K = D + '/dl/openwrt-23.05.5-armsr-armv8-generic-kernel.bin'; HTTP, SSH = 8085, 2285; KEY = D + '/out/vm-key'
def ssh(c, t=60): return subprocess.run(['ssh', '-i', KEY, '-p', str(SSH), '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null', '-o', 'LogLevel=ERROR', '-o', 'BatchMode=yes', 'root@127.0.0.1', c], capture_output=True, text=True, timeout=t).stdout
SHIM = {
'wlanconfig': r'''#!/bin/sh
# "ifname create wlandev wifiN wlanmode ap [wlanaddr MAC] -cfg80211" and "ifname list sta"
echo "wlanconfig $*" >> /tmp/driver.log
[ "$2" = create ] || exit 0
d=/fs/class/net/$1; mkdir -p $d; echo $4 > $d/parent; k=$(grep -lx "$4" /fs/class/net/*/parent | wc -l); a=$(cat /fs/class/net/$4/address)
[ $k -gt 1 ] && a=$(printf %02x $((0x${a%%:*} | 2 | (k-1)*4))):${a#*:}
[ "$7" = wlanaddr ] && a=$8
echo $a > $d/address''',
'iw': r'''#!/bin/sh
echo "iw $*" >> /tmp/driver.log
case "$*" in
 "phy "*" interface add "*) /usr/sbin/iw.real phy $2 interface add $5 type $7 && ip link set $5 address $(cat /fs/class/net/$5/address);;
 "dev "*" del") sleep 1; rm -rf /fs/class/net/$2; /usr/sbin/iw.real dev $2 del;;		# the real driver needs a second
 *txpower*|*4addr*) ;;
 *) exec /usr/sbin/iw.real "$@";;
esac''',
'cfg80211tool': '#!/bin/sh\necho "cfg80211tool $*" >> /tmp/driver.log', 'wifitool': '#!/bin/sh\necho "wifitool $*" >> /tmp/driver.log',
}
def edit(r):
    w = lambda p, s, m=0o755: (os.path.lexists(r + p) and os.unlink(r + p), open(r + p, 'w').write(s + '\n'), os.chmod(r + p, m))
    os.rename(r + '/usr/sbin/iw', r + '/usr/sbin/iw.real')
    for n, s in SHIM.items(): w('/usr/sbin/' + n, s)
    for p in ('/lib/netifd/wireless/mac80211.sh', '/lib/wifi/mac80211.sh'): s = open(r + p).read().replace('/sys/class/net', '/fs/class/net'); w(p, s.rstrip('\n'))
    os.makedirs(r + '/fs/class/net'); os.makedirs(r + '/lib/modules/5.15.167')
    for f in glob.glob(D + '/x/hwsim/*.ipk'):
        with tarfile.open(f) as t:
            with tarfile.open(fileobj=t.extractfile('./data.tar.gz')) as t2:
                for m in t2.getmembers():
                    if m.name.endswith('.ko'): open(r + '/lib/modules/5.15.167/' + os.path.basename(m.name), 'wb').write(t2.extractfile(m).read())
                    if '/regulatory.db' in m.name and m.isfile(): open(r + '/lib/firmware/' + os.path.basename(m.name), 'wb').write(t2.extractfile(m).read())
    for d in ('modules.d', 'modules-boot.d'): shutil.rmtree(r + '/etc/' + d); os.makedirs(r + '/etc/' + d)
    w('/etc/inittab', '::sysinit:/etc/init.d/rcS S boot\n::shutdown:/etc/init.d/rcS K shutdown\nttyAMA0::askfirst:/usr/libexec/login.sh', 0o644)
    p = '/lib/preinit/80_mount_root'; s = open(r + p).read(); w(p, s.replace('\tmount_root\n', '\tmount_root ram\n').rstrip('\n'))      # overlay in RAM
    if not os.path.exists(KEY): subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', KEY], check=True)
    shutil.copy(KEY + '.pub', r + '/etc/dropbear/authorized_keys'); os.chmod(r + '/etc/dropbear/authorized_keys', 0o600)
    w('/lib/preinit/81_be85_factory', 'be85_factory() { echo bc:07:1d:00:00:68 > /tmp/sysinfo/be85_mac; }\nboot_hook_add preinit_main be85_factory')      # there is no factory partition
    w('/etc/uci-defaults/99_vm', '#!/bin/sh\nuci set network.lan.gateway=192.168.1.2; uci commit network; exit 0')      # connections from outside need a way back
    # stands in for /etc/init.d/qca-wifi
    w('/etc/init.d/qca-wifi', r'''#!/bin/sh /etc/rc.common
START=30
start() {
	echo JP > /tmp/sysinfo/be85_region
	for m in compat cfg80211 cmac mac80211; do insmod $m; done; insmod mac80211_hwsim radios=4
	i=0; for b in 2 5 6; do d=/fs/class/net/wifi$i; mkdir -p $d/phy80211; echo "${b}GHz/" > $d/supported_bands; echo 02:be:85:00:00:0$i > $d/address; i=$((i+1)); echo phy$i > $d/phy80211/name; ip link add wifi$((i-1)) type dummy; done
	for w in 1 2 3; do iw.real dev wlan$w del; done; iw.real reg set DE
	wifi config; wifi up; echo done > /tmp/qca-wifi.state
}''')
def image():
    out = FW + 'vm.sqfs'
    if not os.path.exists(out) or os.path.getmtime(out) < max(os.path.getmtime(FW + 'root.sqfs'), os.path.getmtime(__file__)): squash(edit, 'vm.sqfs'); open(out, 'ab').write(b'\0' * (-os.path.getsize(out) % 4096))
    return out
class VM(Emu):
    def __init__(self, name='vm'):
        # the QEMU build of build/emu has no user mode network, a container with the distribution's QEMU has
        img = image(); subprocess.run(['docker', 'rm', '-f', 'be85vm'], capture_output=True)
        a = ['docker', 'run', '--rm', '-i', '--name', 'be85vm', '-p', '127.0.0.1:%d:8080' % HTTP, '-p', '127.0.0.1:%d:2222' % SSH, '-v', K + ':/kernel:ro', '-v', os.path.abspath(img) + ':/root.sqfs:ro', 'be85/qemu',
            'qemu-system-aarch64', '-M', 'virt', '-cpu', 'cortex-a57', '-accel', 'tcg,thread=multi', '-smp', '4', '-m', '768', '-nographic', '-no-reboot', '-kernel', '/kernel', '-append', 'root=/dev/vda rootfstype=squashfs console=ttyAMA0 be85.layout=merged be85.slot=1',
            '-drive', 'file=/root.sqfs,format=raw,if=none,id=d0,readonly=on', '-device', 'virtio-blk-device,drive=d0', '-netdev', 'user,id=n0,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp::8080-192.168.1.1:80,hostfwd=tcp::2222-192.168.1.1:22', '-device', 'virtio-net-device,netdev=n0']
        self.name = name; self.p = subprocess.Popen(a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT); self.buf = self.log = ''; self.pos = 0; self.t0 = time.time()
    def kill(self): subprocess.run(['docker', 'kill', 'be85vm'], capture_output=True); super().kill()
if __name__ == '__main__':
    e = VM(); watch(e, 'vm.log'); booted(login(e)); print('up after %d s' % (time.time() - e.t0), flush=True)
    for c in sys.argv[1:] or ('ip -br a; brctl show', 'uci show wireless | head -40', 'pidof qca-hapd-supp; ls -la /var/run/hostapd', 'ubus call network.wireless status | head -30', 'logread | tail -30'): print('$', c); print(sh(e, c, 100)); print(flush=True)
    if len(sys.argv) < 2:
        print('running, LuCI at http://127.0.0.1:%d' % HTTP, flush=True)
        while e.p.poll() is None: e.pump(1)
    e.kill(); os._exit(0)
