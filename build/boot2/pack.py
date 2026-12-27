#!/usr/bin/env python3
"""Build BE85 second-stage images.
  pack.py uboot2 <u-boot.bin> <out.itb>                       FIT the stock U-Boot accepts as volume "kernel"
  pack.py linux <kernel.lzma> <board.dtb> <out.itb>           FIT for volume "linux"
  pack.py package <out.itb> <linux.itb> <rootfs.sqfs> [uboot2.itb] [version] [wipe]    update package for "be85 flash" / recovery page
  pack.py slot <out.ubi> <uboot2.itb> <linux.itb> <rootfs.sqfs> [overlay MiB]   whole 48 MiB slot image for the first installation
  pack.py trial <same arguments>                              the same, but only the first power-on starts it, all later ones start slot 0
"""
import os, struct, subprocess, sys, tempfile, zlib
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(H + '/../..')
MK = R + '/build/uboot/src-boot2/tools/mkimage'; HB = R + '/toolchains/openwrt-19.07.10-arm-gcc7.5/staging_dir/host/bin/'
CONF, COMPAT, LOAD, LEB, PEBS, HEAD = 'config@BE85_2_0_0', 'tplink,deco-be85-v2', 0x4c400000, 0x1f000, 384, 48        # HEAD: blocks left free for updates, as in be85_boot2.c
STUB = '''/dts-v1/;
/ { #address-cells = <2>; #size-cells = <2>; model = "BE85 second stage loader"; compatible = "%s";
    chosen { }; memory { device_type = "memory"; reg = <0 0x40000000 0 0x40000000>; }; };''' % COMPAT
def node(name, path, props, h=('sha256',)):
    s = '%s { data = /incbin/("%s"); %s' % (name, os.path.abspath(path), props)
    return s + ''.join(' hash@%d { algo = "%s"; };' % (i + 1, a) for i, a in enumerate(h)) + ' };\n'
def fit(out, root, images, confs):
    with tempfile.TemporaryDirectory() as t:
        its = t + '/x.its'
        open(its, 'w').write('/dts-v1/;\n/ { %s #address-cells = <1>;\nimages {\n%s};\n%s};\n' % (root, images, confs))
        r = subprocess.run([MK, '-f', its, out], capture_output=True, text=True)
        if r.returncode or not os.path.exists(out): sys.exit('mkimage failed:\n' + r.stdout + r.stderr)
    print(out, os.path.getsize(out))
def confs(d, names=(CONF,)): return 'configurations { default = "%s"; %s};\n' % (CONF, ''.join('%s { description = "%s"; kernel = "kernel@1"; fdt = "fdt@1"; }; ' % (n, d) for n in names))
def uboot2(ub, out):
    if any(b'\n' + w in open(ub, 'rb').read() for w in (b'Content-Length: ', b'Referer:', b'Content-Type: multipart/form-data; boundary=')):
        sys.exit('this image cannot be uploaded through the first recovery page: it takes such a line in the file for a request header')
    with tempfile.TemporaryDirectory() as t:
        open(t + '/s.dts', 'w').write(STUB)
        subprocess.run(['dtc', '-I', 'dts', '-O', 'dtb', '-o', t + '/s.dtb', t + '/s.dts'], check=True, capture_output=True)
        # crc32 and sha1 are the hashes the stock U-Boot already checks in its own images
        fit(out, 'description = "BE85 second stage";', node('kernel@1', ub, 'description = "U-Boot 2nd stage"; type = "kernel"; arch = "arm"; os = "linux"; '
            'compression = "none"; load = <%#x>; entry = <%#x>;' % (LOAD, LOAD), ('crc32', 'sha1')) +
            node('fdt@1', t + '/s.dtb', 'description = "stub"; type = "flat_dt"; arch = "arm"; compression = "none";', ('crc32', 'sha1')), confs('second stage', (CONF, 'config@al02-c4')))      # al02-c4: what the stock U-Boot asks for when its environment is lost
def linux(k, dtb, out):
    fit(out, 'description = "BE85 kernel";', node('kernel@1', k, 'description = "Linux"; type = "kernel"; arch = "arm64"; os = "linux"; '
        'compression = "lzma"; load = <0x42080000>; entry = <0x42080000>;', ('crc32', 'sha1')) +
        node('fdt@1', dtb, 'description = "BE85 2.0"; type = "flat_dt"; arch = "arm64"; compression = "none";', ('crc32', 'sha1')), confs('OpenWrt'))
def package(out, lin, root, ub=None, ver='test', wipe=None):
    im = node('linux', lin, 'description = "kernel FIT"; type = "firmware"; arch = "arm64"; compression = "none"; load = <0>;')
    im += node('rootfs', root, 'description = "root file system"; type = "filesystem"; arch = "arm64"; compression = "none";')
    if ub: im += node('uboot2', ub, 'description = "second stage"; type = "firmware"; arch = "arm"; compression = "none"; load = <0>;')
    fit(out, 'description = "BE85 system %s"; compatible = "%s";%s' % (ver, COMPAT, ' be85,wipe-overlay;' if wipe else ''), im, '')
def settings(**kv):
    """content of the volume "ubootenv": crc32, flag, key=value..."""
    d = b''.join(b'%s=%s\0' % (k.encode(), v.encode()) for k, v in kv.items()).ljust(0x4000 - 5, b'\0')
    return struct.pack('<I', zlib.crc32(d)) + b'\1' + d
def trial(*a): slot(*a, env=settings(boot_once='system', boot_target='stock'))
def slot(out, ub, lin, root, overlay=None, env=None):
    n = lambda p: -(-os.path.getsize(p) // LEB)
    used = n(ub) + n(lin) + n(root) + 2; free = PEBS - 20 - 4 - used        # 20 bad block reserve, 2 layout, 1 WL, 1 EBA
    ov = free - HEAD if overlay is None else int(float(overlay) * (1 << 20) / LEB)
    if ov < 17 or ov > free: sys.exit('no room: %d blocks used, %d left for the overlay' % (used, free))
    v = [('kernel', 'static', ub, n(ub)), ('linux', 'static', lin, n(lin)), ('ubi_rootfs', 'dynamic', root, n(root)),
         ('ubootenv', 'dynamic', None, 1), ('ubootenv2', 'dynamic', None, 1), ('rootfs_data', 'dynamic', None, ov)]
    with tempfile.TemporaryDirectory() as t:
        if env: open(t + '/env', 'wb').write(env); v[3] = ('ubootenv', 'dynamic', t + '/env', 1)
        c = ''
        for i, (name, ty, f, l) in enumerate(v):
            c += '[%s]\nmode=ubi\nvol_id=%d\nvol_type=%s\nvol_name=%s\nvol_size=%d\n' % (name, i, ty, name, l * LEB) + ('image=%s\n' % os.path.abspath(f) if f else '')
        open(t + '/c.ini', 'w').write(c)
        subprocess.run([HB + 'ubinize', '-m', '2048', '-p', '128KiB', '-s', '2048', '-o', out, t + '/c.ini'], check=True)
    print(out, os.path.getsize(out), 'overlay blocks', ov)
if __name__ == '__main__':
    f = {'uboot2': uboot2, 'linux': linux, 'package': package, 'slot': slot, 'trial': trial}.get(sys.argv[1] if len(sys.argv) > 1 else '')
    if not f: sys.exit(__doc__)
    f(*sys.argv[2:])
