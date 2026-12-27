"""A new version is confirmed only after an answer from the network, later starts of the same version without it."""
from fwlib import *
img = fresh('cf', test_slot()); BC = 'fw_printenv -n bootcount 2>&1; cat /etc/be85-confirmed; logread | grep "be85: .*confirmed"'
def start(): e = Emu(img, 'cf'); e.expect('be85: booting the system', 100); watch(e, 'confirm.log'); return booted(login(e))
def wait(e, f, n=20):
    for _ in range(n):
        r = sh(e, 'sleep 10; ' + BC, 200)
        if f(r): return True, r
    return False, r
conf = lambda r: 'start confirmed' in r and 'not defined' in r
e = start(); a, r = wait(e, lambda r: 'no answer from the network' in r); ok('waits for the network', a, r)
r = sh(e, 'sleep 60; ' + BC, 200); ok('still not confirmed a minute later', re.search('^1$', r, re.M) and not conf(r), r)
J = 'ubus call network.interface dump | jsonfilter -e \'@.interface[@.proto="%s" && @.up=true]["ipv4-address"][*].address\''
print('  static:', sh(e, J % 'static'), '| dhcp:', sh(e, J % 'dhcp')); ok('address query works on the real output', '127.0.0.1' in sh(e, J % 'static') and not sh(e, J % 'dhcp'))
sh(e, ANSWER.replace('nud reachable', 'nud stale')); r = sh(e, 'sleep 15; ' + BC, 100); ok('a stale neighbour is not enough', not conf(r), r)
sh(e, ANSWER); a, r = wait(e, conf, 6); ok('confirmed after an answer', a, r); sh(e, 'sync'); e.kill()
e = start(); a, r = wait(e, conf); ok('next start of the same version confirmed without network', a and 'no answer' not in r, r)
V = '/usr/libexec/be85/volumes id'; a = sh(e, V); b = sh(e, 'head -c 50 /dev/zero | %s - 2>&1; echo rc=$?' % V)
ok('a root file system that cannot be read has no name', re.fullmatch('[0-9a-f]{32}', a.splitlines()[-1]) and b.endswith('rc=1') and not re.search('[0-9a-f]{32}', b), (a, b))
sh(e, 'echo another > /etc/be85-confirmed; sync'); e.kill()
e = start(); a, r = wait(e, lambda r: 'no answer from the network' in r); ok('another version has to prove it again', a and not conf(r), r); e.kill(); os._exit(0)
