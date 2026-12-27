"""U-Boot environment erased: the unit as it is today (stock only) versus with the second stage installed."""
from t_flash import *
def run(img, name):
    N.write(img, N.ENV, b'', N.ENVSZ); out = []
    for k in range(2):
        e = Emu(img, name)
        try: i, m = e.expect(r'be85: booting the .*|Jumping to AARCH64|^IPQ9574# ', 120); out.append(m.group(0)); 
        except Exception as x: out.append(repr(x)[-200:])
        if 'be85' in out[-1]: e.expect('Jumping to AARCH64', 60)
        e.kill()
    try: ev = {k.decode(): v.decode() for k, v in N.env(img).items() if k in (b'tp_boot_idx', b'config_name', b'ubi_expansion')}
    except AssertionError: ev = 'no valid env'
    return out, ev
print('stock only      :', run(fresh('v0', None), 'v0')); print('uboot2, dual    :', run(fresh('v1'), 'v1'))
img = fresh('v2'); e = con(img, 'v2'); cmd(e, 'be85 merge erase-stock-firmware', 200); e.kill(); shutil.copyfile(img, H + '/run/merged-clean.nand'); print('uboot2, merged  :', run(img, 'v2'))
