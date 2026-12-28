"""Update from the running system in the merged layout: refused files, also with -F, a good package, configuration kept.  Power cuts: t_upcut.py"""
from fwlib import *; 
O2 = FW
def variant():
    """update package with the same root file system and another version text"""
    squash(lambda r: open(r + '/etc/be85-version', 'w').write('V2-TEST\n'), 'root-v2.sqfs')
    subprocess.run(['python3', 'pack.py', 'package', O2 + 'v2.itb', 'out/linux.itb', O2 + 'root-v2.sqfs', '', 'V2'], check=True, cwd=H2, stdout=subprocess.DEVNULL)
if __name__ == '__main__':
    if not os.path.exists(O2 + 'v2.itb') or os.path.getmtime(O2 + 'v2.itb') < os.path.getmtime(O2 + 'root.sqfs'): variant()
    img = fresh('up', test_slot()); _, e = boot(img, 'up', '', keys='tpl')
    ok('merge', 'merged' in cmd(e, 'be85 merge erase-stock-firmware', 300)); cmd(e, 'be85 set bootargs_extra mem=896M'); e.kill()
    e = Emu(img, 'up', load=[(O2 + 'v2.itb', AD)], reboot=True); watch(e, 'upgrade.log'); booted(login(e)); ok('layout', 'be85.layout=merged' in sh(e, 'cat /proc/cmdline'))
    ok('package in /tmp', put(e, O2 + 'v2.itb', 'v2.itb')); print(sh(e, 'df -h /overlay /tmp; cat /etc/be85-version'))
    sh(e, 'head -c 5000000 /tmp/v2.itb > /tmp/bad.itb; head -c 5000000 /dev/urandom > /tmp/tp.bin')
    for f in ('bad.itb', 'tp.bin'): r = sh(e, 'sysupgrade -T /tmp/%s; echo rc=$?' % f, 100); ok('refuse ' + f, 'rc=1' in r, r.splitlines()[-3:])
    # forced: one changed byte in the root file system
    sh(e, 'cp /tmp/v2.itb /tmp/flip.itb; printf "\\377\\000\\377" | dd of=/tmp/flip.itb bs=1 seek=12000000 conv=notrunc'); n = {k: x[0] for k, x in U.volumes(img, 1).items() if k != 'rootfs_data'}
    e.send('sysupgrade -F /tmp/flip.itb\n'); i, _ = e.expect('the running system stays in place|Update complete', 600); m = e.log[-400:]; e.expect('be85: booting the system', 300); booted(login(e))
    ok('sysupgrade -F with a damaged package changes nothing', 'stays in place' in m and 'checksum error' in m and {k: x[0] for k, x in U.volumes(img, 1).items() if k in ('kernel', 'linux', 'ubi_rootfs')} == {k: n[k] for k in ('kernel', 'linux', 'ubi_rootfs')} and 'V2-TEST' not in sh(e, 'cat /etc/be85-version'), m[-200:])
    ok('package in /tmp again', put(e, O2 + 'v2.itb', 'v2.itb'))
    r = sh(e, '/usr/libexec/validate_firmware_image /tmp/v2.itb', 100); ok('LuCI check accepts the package', '"valid": true' in r, r[-300:])
    sh(e, 'uci set system.@system[0].hostname=KEEPME; uci delete network.@device[0].macaddr; uci commit; echo extra > /etc/not-in-backup; sync')
    e.send('sysupgrade -v /tmp/v2.itb\n'); e.expect('Update complete|Changing the volume names failed|stays in place|be85: booting the system', 900); print(e.log[-1800:]); e.pos = e.log.rfind('sysupgrade -v /tmp'); e.expect('be85: booting the system', 300)
    booted(login(e)); v = sh(e, 'cat /etc/be85-version; uci get system.@system[0].hostname; ls /etc/not-in-backup; /usr/libexec/be85/volumes dev ubi_rootfs_old; fw_printenv -n bootcount'); print(v)
    ok('new version runs, configuration kept, rest of the overlay empty', 'V2-TEST' in v and 'KEEPME' in v and 'No such file' in v)
    ok('kept settings without an address for br-lan get it', 'pinned' in sh(e, '[ "$(uci -q get network.@device[0].macaddr)" = "$(cat /tmp/sysinfo/be85_mac)" ] && echo pinned'))
    for _ in range(12):
        r = sh(e, ANSWER + '; sleep 20; fw_printenv -n bootcount 2>&1; /usr/libexec/be85/volumes dev ubi_rootfs_old', 200)
        if 'ubi0' not in r and 'not defined' in r: break
    ok('the package without uboot2 left the boot loader alone', U.volumes(img, 1)['kernel'][0] == n['kernel'])
    ok('start confirmed, old volumes removed', 'ubi0' not in r and 'not defined' in r, r); e.kill()
