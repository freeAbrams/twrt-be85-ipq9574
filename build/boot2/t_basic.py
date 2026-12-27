from lib import *
img = fresh('dual'); _, e = boot(img, 'dual', 'REPORT version', 250); r = report(e, 60)
print(get(r, 'env')); print(get(r, 'boots-on-overlay'), get(r, 'confirmed')); time.sleep(1); print('writes outside slot 1 up to login:', sorted(blocks(e) - S1)); e.kill()
_, e = boot(img, 'dual', 'REPORT version', 250); r = report(e, 60); print('2nd boot', get(r, 'env'), get(r, 'boots-on-overlay'), 'defaults msg:', 'no valid settings' in e.log)
print('writes outside slot 1:', sorted(blocks(e) - S1)); e.kill()
