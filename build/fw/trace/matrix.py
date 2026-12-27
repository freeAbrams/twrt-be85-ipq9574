#!/usr/bin/env python3
"""Compare the new netifd handler with the stock scripts over band x mode x width x channel.  usage: matrix.py [runs]"""
import subprocess, os, re, sys, glob
W = os.path.dirname(os.path.abspath(__file__))
R = {0: ('A', 'phy1', '2g'), 1: ('B', 'phy2', '5g'), 2: ('C', 'phy3', '6g')}
HW = {'2g': {'HT': '11ng', 'HE': '11axg', 'EHT': '11beg'}, '5g': {'HT': '11na', 'VHT': '11ac', 'HE': '11axa', 'EHT': '11bea'}, '6g': {'HE': '11axa', 'EHT': '11bea'}}
C2 = [('HT20', 1), ('HT40', 3), ('HT40', 9), ('HE20', 13), ('HE40', 6), ('EHT20', 0), ('EHT40', 0), ('EHT40', 5), ('EHT40', 11), ('HE40', 0)]
C5 = [('HT20', 36), ('HT40', 40), ('VHT80', 52), ('VHT160', 64), ('HE40', 100), ('HE160', 120), ('EHT80', 144), ('EHT160', 48), ('EHT160', 136), ('EHT160', 0)]
C6 = [('HE20', 37), ('HE40', 41), ('HE80', 53), ('HE160', 69), ('EHT20', 93), ('EHT40', 33), ('EHT80', 85), ('EHT160', 61), ('EHT320', 69), ('EHT320', 0)]
def stock(cfg):
    s = ''
    for i, (m, ch) in cfg.items():
        d, phy, b = R[i]; g, w = re.match(r'(\D+)(\d+)', m).groups()
        s += f"config wifi-device 'wifi{i}'\n\toption type 'qcawificfg80211'\n\toption macaddr '02:BE:85:00:00:6{d}'\n\toption hwmode '{HW[b][g]}'\n\toption htmode 'HT{w}'\n\toption channel '{ch}'\n\toption country 'JP'\n\toption disabled '0'\n" + ("\toption band '3'\n" if b == '6g' else '')
        s += f"\nconfig wifi-iface 'ath{i}'\n\toption device 'wifi{i}'\n\toption network 'lan'\n\toption mode 'ap'\n\toption ssid 'net{i}'\n\toption encryption 'none'\n\n"
    return s
def new(cfg):
    s = ''
    for i, (m, ch) in cfg.items():
        d, phy, b = R[i]
        s += f"config wifi-device 'radio{i}'\n\toption type 'mac80211'\n\toption phy '{phy}'\n\toption band '{b}'\n\toption htmode '{m}'\n\toption channel '{ch or 'auto'}'\n\toption country 'JP'\n\n"
        s += f"config wifi-iface 'd{i}'\n\toption device 'radio{i}'\n\toption network 'lan'\n\toption mode 'ap'\n\toption ssid 'net{i}'\n\toption encryption 'none'\n\n"
    return s
KEY = re.compile(r'^(channel|hw_mode|op_class|ieee80211[a-z]+|\w+_oper_\w+|punct_bitmap)=')
def facts(out, i):
    r = {}
    for l in open(f'{W}/{out}/hostapd-ath{i}.conf'):
        l = l.strip()
        if KEY.match(l): k, v = l.split('=', 1); r[k] = v.strip()
        if l.startswith('ht_capab='): r['ht'] = ' '.join(sorted(x for x in re.findall(r'\[([^\]]+)\]', l) if x.startswith(('HT', 'SHORT'))))
    for f in glob.glob(f'{W}/{out}/calls*.log'):
        for l in open(f):
            m = re.match(rf'cfg80211tool ath{i} (mode|channel) (.*)', l)
            if m: r['cmd ' + m[1]] = m[2].strip()
    return r
bad = 0
for n in range(int(sys.argv[1]) if len(sys.argv) > 1 else len(C2)):
    cfg = {0: C2[n], 1: C5[n], 2: C6[n]}
    open(W + '/t/ms.cfg', 'w').write(stock(cfg)); open(W + '/t/mn.cfg', 'w').write(new(cfg))
    subprocess.run([W + '/oracle.sh', W + '/t/ms.cfg'], capture_output=True); subprocess.run([W + '/new.sh', W + '/t/mn.cfg'], capture_output=True)
    for i in range(3):
        try: a, b = facts('out', i), facts('out2', i)
        except FileNotFoundError as e: print('MISSING', cfg[i], e); bad += 1; continue
        d = {k: (a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}
        print('same' if not d else 'DIFF', R[i][2], *cfg[i], '' if not d else '(stock, new): ' + str(d), flush=True); bad += bool(d)
print('differences:', bad)
