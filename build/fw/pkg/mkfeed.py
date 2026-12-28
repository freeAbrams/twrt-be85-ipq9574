#!/usr/bin/env python3
"""Local package feed: kernel (stock 5.4.213), be85-kernel (its modules), be85-vendor (driver tools, firmware), be85-wifi (iwinfo/rpcd parts),
luci-proto-fleth (MAP-E / DS-Lite, scripts only, can also be installed on a running unit)"""
import glob, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile
H = os.path.dirname(os.path.abspath(__file__)); D = H + '/..'; sys.path.insert(0, H); import stock
F = os.path.abspath(sys.argv[1]); assert os.path.basename(F) == 'feed'; os.makedirs(F, exist_ok=True)
for f in glob.glob(F + '/*.ipk') + glob.glob(F + '/Packages'): os.unlink(f)
KVER = '5.4.213-1-be85'; index = []
def tgz(files):
    b = io.BytesIO(); gz = gzip.GzipFile(fileobj=b, mode='wb', mtime=0); t = tarfile.open(fileobj=gz, mode='w', format=tarfile.GNU_FORMAT)
    for name, val, mode in files:
        i = tarfile.TarInfo('./' + name); i.mtime = 1735000000
        if mode == 'd': i.type = tarfile.DIRTYPE; i.mode = 0o755; t.addfile(i)
        elif mode == 'l': i.type = tarfile.SYMTYPE; i.linkname = val; i.mode = 0o777; t.addfile(i)
        else: i.mode = mode; i.size = len(val); t.addfile(i, io.BytesIO(val))
    t.close(); gz.close(); return b.getvalue()
def ipk(name, ver, desc, tree=None, extra='', arch='aarch64_generic', scripts={}):
    files = []
    if tree:
        for r, ds, fs in os.walk(tree):
            rel = os.path.relpath(r, tree)
            if rel != '.': files.append((rel, None, 'd'))
            for f in sorted(fs) + [d for d in ds if os.path.islink(r + '/' + d)]:
                p = r + '/' + f; q = os.path.normpath(rel + '/' + f)
                files.append((q, os.readlink(p), 'l') if os.path.islink(p) else (q, open(p, 'rb').read(), os.stat(p).st_mode & 0o777))
    size = sum(len(v) for _, v, m in files if m not in ('d', 'l'))
    c = f'Package: {name}\nVersion: {ver}\n{extra}Architecture: {arch}\nInstalled-Size: {size}\nSection: base\nDescription: {desc}\n'
    x = tgz([('debian-binary', b'2.0\n', 0o644), ('data.tar.gz', tgz(files), 0o644), ('control.tar.gz', tgz([('control', c.encode(), 0o644)] + [(n, v.encode(), 0o755) for n, v in scripts.items()]), 0o644)])
    fn = f'{name}_{ver}_{arch}.ipk'; open(F + '/' + fn, 'wb').write(x)
    index.append(c.replace('Installed-Size', f'Filename: {fn}\nSize: {len(x)}\nSHA256sum: {hashlib.sha256(x).hexdigest()}\nInstalled-Size', 1))
km = json.load(open(D + '/out/kmods.json'))
# names without a module file in OpenWrt whose function is built into this kernel or belongs to a module that is present
EXTRA = '''kmod-ata-ahci kmod-ata-core kmod-crypto-acompress kmod-crypto-aead kmod-crypto-ccm kmod-crypto-crc32c kmod-crypto-ctr kmod-crypto-deflate
 kmod-crypto-gcm kmod-crypto-gf128 kmod-crypto-ghash kmod-crypto-hash kmod-crypto-manager kmod-crypto-null kmod-crypto-sha1 kmod-crypto-sha256
 kmod-crypto-sha512 kmod-crypto-rng kmod-crypto-seqiv kmod-crypto-hmac kmod-crypto-cbc kmod-crypto-ecb kmod-crypto-des kmod-crypto-authenc kmod-crypto-cmac
 kmod-crypto-echainiv kmod-crypto-arc4 kmod-crypto-md5 kmod-crypto-user kmod-crypto-cts kmod-crypto-xts kmod-fs-ext4 kmod-fs-squashfs kmod-fs-exportfs
 kmod-input-core kmod-lib-crc16 kmod-libphy kmod-lib-zlib-deflate kmod-lib-zlib-inflate kmod-lib-lzo kmod-lib-lz4 kmod-lib-textsearch kmod-loop kmod-nf-conntrack6
 kmod-nf-ipt kmod-nf-ipt6 kmod-nf-nat6 kmod-ipt-nat6 kmod-nls-base kmod-phylib kmod-scsi-core kmod-usb-core kmod-usb2 kmod-usb-ehci kmod-usb3 kmod-usb-storage
 kmod-cfg80211 kmod-sched-core kmod-sched kmod-gpio-button-hotplug kmod-leds-gpio kmod-i2c-core kmod-mdio-devres kmod-ebtables kmod-lib-crc32c kmod-ipt-conntrack
 kmod-nf-reject kmod-nf-reject6'''.split()
ipk('kernel', KVER, 'TP-Link kernel 5.4.213 of firmware 1.3.0, in the UBI volume linux')
with tempfile.TemporaryDirectory() as t:
    # libc is not in the public feeds; take it from the official root file system of the same release
    with tarfile.open(D + '/../boot2/in/openwrt-23.05.5-armsr-armv8-rootfs.tar.gz') as r:
        for n in ('./lib/libc.so', './lib/ld-musl-aarch64.so.1', './usr/bin/ldd'): r.extract(n, t + '/c', filter='tar')
    os.chmod(t + '/c/lib/libc.so', 0o755); ipk('libc', '1.2.4-4', 'C library (musl)', t + '/c', 'Depends: libgcc\nEssential: yes\n')
    v, w, k = t + '/v', t + '/w', t + '/k'; stock.copy(v)
    os.makedirs(k + '/lib/modules'); shutil.move(v + '/lib/modules/5.4.213', k + '/lib/modules/5.4.213')
    # load lists of the stock firmware without the dropped modules; the Wi-Fi driver and ecm have their own init scripts
    have = {os.path.basename(m)[:-3].replace('-', '_') for m in km['keep']}
    for d in ('modules.d', 'modules-boot.d'):
        os.makedirs(k + '/etc/' + d)
        for f in sorted(glob.glob(stock.S + '/etc/%s/*' % d)):
            L = [l.strip() for l in open(f) if l.strip() and l.split()[0].replace('-', '_') in have]
            # modules on top of the PPE wait forever when it did not come up; /etc/init.d/be85-board loads them after a check
            n = os.path.basename(f); t2 = 'be85/modules-ppe.d' if re.match(r'5\d-qca-(nss|hyfi)', n) else d
            os.makedirs(k + '/etc/' + t2, exist_ok=True)
            if L: open(k + '/etc/%s/%s' % (t2, n), 'w').write('\n'.join(L) + '\n')
    ipk('be85-kernel', KVER, 'Kernel modules of the TP-Link firmware 1.3.0', k, f'Depends: kernel (= {KVER})\nProvides: ' + ', '.join(sorted(set(km['provides']) | set(EXTRA))) + '\n')
    ipk('be85-vendor', '1.3.0-1', 'Radio firmware, driver tools, hostapd and board programs from the TP-Link firmware 1.3.0', v,
        'Depends: libc, libgcc1, libstdcpp6, libnl-core200, libnl-genl200, libubox20230523, libubus20230605, libblobmsg-json20230523, libjson-c5\nProvides: ubi-utils, uboot-envtools, iw, iw-full, hostapd, wpad, wpa-supplicant, hostapd-utils, wpa-cli\n')
    B = D + '/out/bin/'
    for s, d in (('libiwinfo.so.20261216', 'usr/lib/libiwinfo.so.20261216'), ('iwinfo', 'usr/bin/iwinfo'), ('rpcd-iwinfo.so', 'usr/lib/rpcd/iwinfo.so'), ('rpcd-luci.so', 'usr/lib/rpcd/luci.so'),
                 ('be85-fit', 'usr/sbin/be85-fit'), ('../../src/iwinfo/devices.txt', 'usr/share/libiwinfo/devices.txt')):
        os.makedirs(os.path.dirname(w + '/' + d), exist_ok=True); shutil.copyfile(B + s, w + '/' + d); os.chmod(w + '/' + d, 0o644 if d.endswith('txt') else 0o755)
    ipk('be85-wifi', '2026.12.26-1', 'iwinfo with Wi-Fi 7 and QCA station data, and the rpcd modules built for it', w,
        'Depends: libc, libgcc1, libubox20230523, libubus20230605, libuci20130104, libnl-tiny1, rpcd\nProvides: iwinfo, libiwinfo, libiwinfo-data, rpcd-mod-iwinfo, rpcd-mod-luci\n')
    # fleth without the parts that need nftables (ipip6hp), the fixed address tunnel (ipip6h) and the old Lua pages
    f, S = t + '/f', D + '/src/fleth/'
    for s, d, m in [('root/' + x, x, 0o755) for x in ('lib/netifd/proto/fleth.sh', 'usr/sbin/fleth', 'usr/share/fleth/common.sh')] \
                 + [('root/' + x, x, 0o644) for x in ('usr/sbin/fleth-map-e.lua', 'usr/share/luci/menu.d/luci-app-fleth.json', 'usr/share/rpcd/acl.d/luci-app-fleth.json')] \
                 + [('htdocs/' + x, 'www/' + x, 0o644) for x in ('luci-static/resources/protocol/fleth.js', 'luci-static/resources/view/fleth.js', 'luci-static/resources/view/fleth-hook.js')]:
        os.makedirs(os.path.dirname(f + '/' + d), exist_ok=True); shutil.copyfile(S + s, f + '/' + d); os.chmod(f + '/' + d, m)
    l = f + '/usr/lib/lua/luci/i18n/'; os.makedirs(l)
    for a, b in (('zh_Hans', 'zh-cn'), ('ja', 'ja')): subprocess.run([sys.executable, H + '/mklmo.py', S + 'po/%s/fleth.po' % a, l + 'fleth.%s.lmo' % b], check=True); os.chmod(l + 'fleth.%s.lmo' % b, 0o644)
    ipk('luci-proto-fleth', '1.1-1be85', 'Automatic MAP-E and DS-Lite for Japan (fleth), source ports set by fw3', f, 'Depends: libc, luci-base, luci-proto-ipv6, lua, resolveip, jsonfilter, kmod-ip6-tunnel\n', 'all',
        {'postinst': '#!/bin/sh\n[ -n "$IPKG_INSTROOT" ] && exit 0\nrm -rf /tmp/luci-indexcache* /tmp/luci-modulecache\n/etc/init.d/rpcd reload\n'
                     'echo "fleth: the protocol appears after /etc/init.d/network restart (Wi-Fi goes down for a moment)"\nexit 0\n'})
open(F + '/Packages', 'w').write('\n'.join(index))
print('feed:', ', '.join('%s %d KiB' % (f, os.path.getsize(F + '/' + f) >> 10) for f in sorted(os.listdir(F)) if f.endswith('ipk')))
