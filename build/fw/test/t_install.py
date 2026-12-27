"""The two ways to install on an untouched unit, with the built images.  usage: t_install.py serial | stock
serial: the stock U-Boot starts uboot2 from RAM, "be85 flash" writes slot 1.  stock: tools of the stock system write be85-trial.ubi, no console input."""
from fwlib import *
F = lambda f: open(f, 'rb').read(); stock = lambda n: shutil.copyfile(H + '/run/stock.nand', H + '/run/%s.nand' % n) and os.chmod(H + '/run/%s.nand' % n, 0o600) or H + '/run/%s.nand' % n
def prompt(e): e.expect('stop autoboot', 60); e.send('tpl'); e.expect('^IPQ9574# ', 60)
def cmdline(e): e.expect('Jumping to AARCH64', 120); return e.expect(r'Kernel command line: .*\n', 90)[1].group(0)
def serial():
    pkg = FW + 'be85-install.itb'; img = stock('in-serial'); e = Emu(img, 'in-serial', load=[(O + 'uboot2.itb', 0x60000000), (pkg, 0x62000000)]); prompt(e)
    e.send('bootm 0x60000000#config@BE85_2_0_0\n'); e.expect('be85-boot2 \\(', 60); e.expect('stop autoboot', 60); e.send('tpl'); e.expect('^be85-boot2# ', 60); cmd(e, 'be85 status')
    o = cmd(e, 'be85 flash 62000000 %x' % os.path.getsize(pkg), 600); v = U.volumes(img, 1); ok('installed from RAM', 'update complete' in o and U.data(v['ubi_rootfs']).startswith(F(FW + 'root.sqfs')) and U.data(v['kernel']).startswith(F(O + 'uboot2.itb')))
    ok('only slot 1 written', not (blocks(e) - S1)); e.send('be85 boot system\n'); booted(login(e)); ok('OpenWrt runs', 'be85.layout=dual be85.slot=1' in sh(e, 'cat /proc/cmdline')); sh(e, 'sync'); e.kill()
    e = Emu(img, 'in-serial'); ok('a power cycle starts the stock firmware', 'ubi.mtd=rootfs ' in cmdline(e) and 'be85' not in e.log); e.kill()
    e = Emu(img, 'in-serial'); prompt(e); [e.cmd(c) for c in ('setenv tp_boot_idx 1', 'saveenv')]; e.kill()
    e = Emu(img, 'in-serial'); ok('with tp_boot_idx=1 OpenWrt starts', e.expect([r'be85: booting the system in slot 1', r'Kernel command line: ubi\.mtd=rootfs '], 150)[0] == 0); e.kill(); os.unlink(img)
def by_stock():
    T = FW + 'be85-trial.ubi'; n = os.path.getsize(T) // 0x20000; md5 = subprocess.run(['md5sum', T], capture_output=True, text=True).stdout[:32]; img = stock('in-stock')
    N.write(img, N.SLOT[1], F(T), N.SLOTSZ)        # only the way into the emulator, erased again below
    e = Emu(img, 'in-stock'); prompt(e); [e.cmd(c) for c in ('setenv test_mode enable', 'setenv bootargs init=/bin/sh')]; e.send('bootipq\n'); e.expect('Kernel command line', 120)
    for _ in range(30):
        e.pos = len(e.log); e.send('echo up$((1+1))\n')
        try: e.expect('up2', 8); break
        except TimeoutError: pass
    for c in ('mount -t proc proc /proc', 'mount -t sysfs sysfs /sys', 'mount -t tmpfs tmpfs /tmp', 'mount -t tmpfs dev /dev', 'dmesg -n 1', 'mknod /dev/null c 1 3; mkdir -p /tmp/lock',
              'for d in /sys/class/mtd/mtd*[0-9]; do mknod /dev/${d##*/} c $(tr ":" " " < $d/dev); done'): sh(e, c)
    sh(e, 'dd if=/dev/mtd16 of=/tmp/s.ubi bs=131072 count=%d' % n, 300); sh(e, 'mtd erase rootfs_1', 300); a = len(e.nand_ops()); sh(e, 'mtd write /tmp/s.ubi rootfs_1', 600)
    ok('read-back equals the file', md5 in sh(e, 'dd if=/dev/mtd16 bs=131072 count=%d 2> /dev/null | md5sum' % n, 300)); r = sh(e, 'fw_setenv tp_boot_idx 1; fw_printenv tp_boot_idx', 60); w = {p // 64 for _, p, _ in e.nand_ops()[a:]}
    ok('only slot 1 and the U-Boot environment written', 'tp_boot_idx=1' in r and not [b for b in w - S1 if not 76 <= b <= 79], sorted(w - S1)); e.kill()
    start = lambda: (lambda e: (e.expect([r'be85: booting the system in slot 1', r'be85: booting the stock firmware'], 100)[0], e))(Emu(img, 'in-stock'))
    i, e = start(); booted(login(e)); ok('first power-on starts OpenWrt', i == 0, sh(e, 'fw_printenv')); e.kill()
    for k in (2, 3): i, e = start(); ok('power-on %d starts the stock firmware' % k, i == 1 and 'ubi.mtd=rootfs ' in cmdline(e)); e.kill()
    _, e = boot(img, 'in-stock', '', keys='tpl'); cmd(e, 'be85 set boot_once system'); e.kill(); i, e = start(); login(e); sh(e, 'fw_setenv boot_target; sync'); e.kill()
    i, e = start(); ok('stays after "fw_setenv boot_target" in OpenWrt', i == 0); e.kill(); os.unlink(img)
if __name__ == '__main__': (serial if sys.argv[1] == 'serial' else by_stock)(); os._exit(0)
