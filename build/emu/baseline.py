"""Direct stock boot of a fresh copy; saves the console log and the device tree the kernel got."""
import sys, shutil; from emu import *
img = H + '/run/base.nand'; shutil.copyfile(H + '/run/stock.nand', img); os.chmod(img, 0o600)
e = Emu(img, 'base')
try: e.expect(r'BDF\] update bdf', 200)
except Exception as x: print(str(x)[:300])
open(e.d + '/console.log', 'w').write(e.log); e.kill()
