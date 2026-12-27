"""t_browser.js against the emulated unit; screenshots in out/"""
from t_web import *
img = fresh('wh'); w = Web(img, 'wh')
r = subprocess.run(['docker', 'run', '--rm', '--network', 'container:' + w.n.c, '--ipc', 'host', '-u', '%d:%d' % (os.getuid(), os.getgid()), '-e', 'HOME=/tmp', '-v', H2 + '/t_browser.js:/t.js:ro', '-v', O + ':/i:ro', '-v', O + ':/o', net.IMG, 'node', '/t.js'], capture_output=True, text=True, timeout=400); print(r.stdout + r.stderr[-1500:])
ok('installed by the browser', state(img)[:3] == ('B', True, True), state(img)); w.close()
