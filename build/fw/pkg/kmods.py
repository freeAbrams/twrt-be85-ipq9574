#!/usr/bin/env python3
"""Decide which stock modules are kept and which official OpenWrt kmod-* names they satisfy.  Writes out/kmods.json"""
import json, glob, os, re
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(H + '/../../..'); S = R + '/fw-analysis/be85-stock-1.3.0/rootfs'
K = S + '/lib/modules/5.4.213/'
norm = lambda n: n.replace('-', '_')
deps = json.load(open(H + '/data/deps.json')); files = {norm(os.path.basename(f)[:-3]): os.path.basename(f) for f in glob.glob(K + '*.ko')}
# TP-Link features and factory/diagnostic modules.  blockingx stays: ecm links against it.
DROP = set('''ktrk tss_kernel app_classifier app_dpi client_recognition domain_dns domain_libs domain_tip safesearch_dns xt_pctl neighbor_discover
 tp_dhcp_hook statistics traffic_control cleanup_tipc tipc diagchar g_diag usb_f_diag xt_CHECKPORTS xt_V6PORTS ipv6_pass_through br_wifidog
 qca_nss_ppe_mirror_test nss_udp_st rawmode_sim ebt_mark_m'''.split())
keep = {m for m in files if m not in DROP}
broken = {m: [d for d in deps[m] if d not in keep] for m in keep if any(d not in keep for d in deps[m])}
assert not broken, broken
builtin = {norm(os.path.basename(l.strip())[:-3]) for l in open(R + '/build/be65poe-kernel-liveconfig/modules.builtin')}
prov, part = [], {}
for l in open(H + '/data/kmod-files.txt'):
    n, *ko = l.split(); mods = [norm(k[:-3]) for k in ko]
    if not mods: continue
    miss = [m for m in mods if m not in keep and m not in builtin]
    if not miss: prov.append(n)
    elif len(miss) < len(mods): part[n] = miss
if __name__ == '__main__':
    json.dump({'keep': sorted(files[m] for m in keep), 'provides': sorted(prov)}, open(H + '/../out/kmods.json', 'w'), indent=1)
    print('kept', len(keep), 'of', len(files), '| official names provided:', len(prov)); print('partial:', part)
    empty = [l.split()[0] for l in open(H + '/data/kmod-files.txt') if len(l.split()) == 1]; print('packages without modules:', len(empty), empty[:60])
