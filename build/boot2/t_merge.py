"""Merge the two slots, boot the merged system, keep data over reboots, update in place, factory reset."""
from t_flash import *
img = fresh('m1'); e = con(img, 'm1')
o = cmd(e, 'be85 merge'); ok('merge asks for the exact word', 'erases slot 0' in o and not (blocks(e) & S0), sorted(blocks(e) & S0)[:3])
n = len(e.nand_ops()); o = cmd(e, 'be85 merge erase-stock-firmware', 200); print('   ', [x for x in o.splitlines() if 'be85' in x], 'operations', len(e.nand_ops()) - n); ok('merge', 'merged, slot 0 is now the overlay' in o)
e.kill(); shutil.copyfile(img, H + '/run/merged-m1.nand'); print('   ', {k: v[1] for k, v in U.volumes(img, 0).items()}, {k: v[1] for k, v in U.volumes(img, 1).items()})
_, e = boot(img, 'm1', 'REPORT version', 250); r = report(e, 60); print('   ', get(r, 'cmdline'), get(r, 'mount'), get(r, 'overlay')); print('   ', [x for x in get(r, 'mtd') if 'overlay' in x or 'system' in x or 'stock' in x])
rw = sorted(x.rsplit(' ', 1)[0] for x in get(r, 'flags') if int(x.rsplit(' ', 1)[1], 16) & 0x400); ok('only the slots and runtime_data are writable from Linux', [x for x in rw if x in ('system', 'overlay', 'runtime_data')] == ['overlay', 'runtime_data', 'system'] and not any(x.startswith('0:') or x == 'factory_data' for x in rw), rw)
ok('merged system boots, overlay in the other slot', any('ubi1_0 on /overlay' in x for x in get(r, 'mount')) and get(r, 'boots-on-overlay') == ['1'] and any('"overlay"' in x for x in get(r, 'mtd'))); time.sleep(1); ok('no writes outside the slots', not blocks(e) - S0 - S1); e.kill()
_, e = boot(img, 'm1', 'REPORT version', 250); r = report(e, 60); ok('data survives', get(r, 'boots-on-overlay') == ['2']); e.kill()
e = con(img, 'm1', 'fw-B.itb'); o = flash(e, 'fw-B.itb'); ok('update in merged layout uses the atomic path', 'update complete' in o and 'removed first' not in o and state(img)[:3] == ('B', True, True), state(img)); e.kill()
_, e = boot(img, 'm1', 'REPORT version', 250); r = report(e, 60); ok('B boots with old data', get(r, 'version') == ['B'] and get(r, 'boots-on-overlay') == ['3'], (get(r, 'version'), get(r, 'boots-on-overlay'))); e.kill()
e = con(img, 'm1', 'fw-big.itb'); o = flash(e, 'fw-big.itb'); print('   36 MB root file system:', [x for x in o.splitlines() if 'be85' in x][-3:], state(img)); a = 'update complete' in o; e.kill()
if not a:
    e = con(img, 'm1', 'fw-bigwipe.itb'); o = flash(e, 'fw-bigwipe.itb'); print('   wipe package:', [x for x in o.splitlines() if 'be85' in x][-4:], state(img)); e.kill()
_, e = boot(img, 'm1', 'REPORT version', 300); r = report(e, 60); print('   after big:', get(r, 'version'), 'boots', get(r, 'boots-on-overlay')); e.kill()
e = con(img, 'm1'); o = cmd(e, 'be85 wipe', 200); e.kill(); _, e = boot(img, 'm1', 'REPORT version', 300); r = report(e, 60); ok('factory reset', get(r, 'boots-on-overlay') == ['1']); e.kill()
