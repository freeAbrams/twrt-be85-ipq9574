#!/usr/bin/env python3
"""Vendor files taken from the stock 1.3.0 root file system, with the closure of the shared libraries they need.
usage: stock.py list | copy <root dir>"""
import os, re, shutil, subprocess, sys, glob, json
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(H + '/../../..'); S = R + '/fw-analysis/be85-stock-1.3.0/rootfs'
RE = glob.glob(R + '/build/fw/sdk/staging_dir/toolchain*/bin/aarch64-openwrt-linux-readelf')[0]
BIN = '''usr/sbin/iw usr/sbin/wlanconfig usr/sbin/cfg80211tool usr/sbin/cfg80211tool.1 usr/sbin/wifitool usr/sbin/hostapd_cli
 usr/sbin/wpa_cli usr/sbin/thermaltool usr/sbin/apstats usr/sbin/athstats usr/sbin/athdiag usr/sbin/ssdk_sh usr/sbin/aq-fw-download usr/sbin/load_phy_fw
 usr/bin/cnssdaemon usr/bin/main_fanctrl sbin/serdes_optimize etc/fan_config.json
 usr/sbin/ubiattach usr/sbin/ubidetach usr/sbin/ubimkvol usr/sbin/ubirmvol usr/sbin/ubirename usr/sbin/ubiupdatevol usr/sbin/ubinfo usr/sbin/ubirsvol
 usr/sbin/fw_printenv'''.split()
# not ubiformat: "-f image" writes only the first block of our slot image and still returns 0 (stock 1.3.0, seen in the emulator)
WIFI_XML = ['lib/wifi/qcacommands_vap.xml', 'lib/wifi/qcacommands_ol_radio.xml']
FW = 'lib/firmware/IPQ9574/WIFI_FW/qcn9224/'
SKIP_FW = {'firmware_rdp_feature_512P.ini'}
REGIONS = ('JP', 'US')
# these come from OpenWrt packages (same soname, same upstream release line)
FROM_OPENWRT = {'libc.so', 'libgcc_s.so.1', 'libubox.so.20230523', 'libubus.so.20230605', 'libblobmsg_json.so.20230523', 'libjson-c.so.5', 'libuci.so',
                'libnl-3.so.200', 'libnl-genl-3.so.200', 'libstdc++.so.6'}
def needed(f):
    o = subprocess.run([RE, '-d', f], capture_output=True, text=True).stdout
    return re.findall(r'NEEDED.*\[(.*)\]', o)
def closure():
    libs, todo, ext = {}, [S + '/' + b for b in BIN], {}
    while todo:
        f = todo.pop()
        for n in needed(f):
            if n in FROM_OPENWRT: ext.setdefault(n, set()).add(os.path.basename(f)); continue
            if n in libs: continue
            c = [p for p in (S + '/usr/lib/' + n, S + '/lib/' + n, *glob.glob(S + '/**/' + n, recursive=True)) if os.path.exists(p)]
            if not c: sys.exit('library %s needed by %s not found' % (n, f))
            libs[n] = c[0]; todo.append(c[0])
    return libs, ext
def items():
    """(source, destination) pairs relative to the new root"""
    out = [(S + '/' + b, b) for b in BIN + WIFI_XML]
    libs, _ = closure()
    out += [(os.path.realpath(p), 'usr/lib/' + n) for n, p in libs.items()]
    out += [(f, 'ini/' + os.path.relpath(f, S + '/ini')) for f in glob.glob(S + '/ini/**', recursive=True) if os.path.isfile(f)]
    out += [(f, 'lib/phy_fw/' + os.path.basename(f)) for f in glob.glob(S + '/lib/phy_fw/*')]
    out += [(f, 'lib/firmware/' + os.path.basename(f)) for f in glob.glob(S + '/lib/firmware/*.bin')]
    for f in sorted(os.listdir(S + '/' + FW)):
        if f in SKIP_FW or f.startswith('bdwlan') or f == 'regdb.bin': continue
        out.append((S + '/' + FW + f, FW + f))
    for r in REGIONS:
        for f in ('bdwlan.b0001', 'bdwlan.b0002', 'bdwlan.b0004', 'regdb.bin'):
            p = S + '/%s/firmware/IPQ9574/WIFI_FW/qcn9224/%s' % (r, f)
            out.append((p if os.path.exists(p) else S + '/' + FW + f, 'lib/firmware/regions/%s/%s' % (r, f)))
    k = json.load(open(H + '/../out/kmods.json'))['keep']
    out += [(S + '/lib/modules/5.4.213/' + m, 'lib/modules/5.4.213/' + m) for m in k]
    return out
LINKS = {'lib/firmware/qcn9224/' + f: '/lib/firmware/IPQ9574/WIFI_FW/qcn9224/' + f for f in os.listdir(S + '/' + FW) if f not in SKIP_FW and not f.startswith('bdwlan') and f != 'regdb.bin'}
LINKS.update({'lib/firmware/qcn9224/' + f: '/tmp/qcn9224/' + f for f in ('bdwlan.b0001', 'bdwlan.b0002', 'bdwlan.b0004', 'regdb.bin', 'caldata_2.b0001', 'caldata_3.b0004', 'caldata_4.b0002')})
LINKS['usr/sbin/fw_setenv'] = 'fw_printenv'
LINKS.update({'lib/firmware/firmware_rdp_feature.ini': '/' + FW + 'firmware_rdp_feature.ini', 'vendor/firmware/qcn9224/Data.msc': '/' + FW + 'Data.msc', 'vendor/firmware/IPQ9574/Data.msc': '/' + FW + 'Data.msc'})
def copy(root):
    for s, d in items():
        d = root + '/' + d; os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(s, d)
        os.chmod(d, 0o755 if '/bin/' in d or '/sbin/' in d or '.so' in d else 0o644)
    for l, t in LINKS.items():
        l = root + '/' + l; os.makedirs(os.path.dirname(l), exist_ok=True)
        if os.path.lexists(l): os.unlink(l)
        os.symlink(t, l)
    open(root + '/lib/firmware/IPQ9574/caldata.bin', 'w')
if __name__ == '__main__':
    if sys.argv[1] == 'copy': copy(sys.argv[2])
    else:
        libs, ext = closure(); print('vendor libs:', {k: os.path.getsize(os.path.realpath(v)) for k, v in libs.items()}); print('from OpenWrt:', {k: sorted(v)[:4] for k, v in ext.items()})
        i = items(); print(len(i), 'files', sum(os.path.getsize(s) for s, _ in i) >> 10, 'KiB')
