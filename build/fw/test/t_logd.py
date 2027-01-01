"""Several programs read the log at once (pkg/ubox-logd.patch): nothing may be lost.  The logd of 23.05.5 is tried afterwards in the same machine, it has to fail."""
import vm; from vm import *; from t_wifi import setup; import hashlib, io, urllib.request
IPK, SUM = 'logd_2022-08-13-4c7b720b-2_aarch64_generic.ipk', '100bba3dc73e927f51a7aae789f90f780021679c3c6c71b225a20241c6e9577a'
def old():
    f = D + '/dl/' + IPK
    if not os.path.exists(f): open(f, 'wb').write(urllib.request.urlopen('https://downloads.openwrt.org/releases/23.05.5/packages/aarch64_generic/base/' + IPK, timeout=60).read())
    b = open(f, 'rb').read(); assert hashlib.sha256(b).hexdigest() == SUM
    with tarfile.open(fileobj=io.BytesIO(b)) as t, tarfile.open(fileobj=t.extractfile('./data.tar.gz')) as t2: return t2.extractfile('./sbin/logd').read()
def image():
    """the old one goes into the image of the virtual machine as /sbin/logd.old"""
    edit = vm.edit; vm.edit = lambda r: (edit(r), open(r + '/sbin/logd.old', 'wb').write(old()), os.chmod(r + '/sbin/logd.old', 0o755))
    if os.path.exists(FW + 'vm.sqfs'): os.unlink(FW + 'vm.sqfs')
    return vm.image()
pid = lambda e: sh(e, 'pidof logd'); fds = lambda e: int(sh(e, 'ls /proc/$(pidof logd)/fd | wc -l')); rss = lambda e: int(sh(e, 'sed -n "s/VmRSS:[^0-9]*\\([0-9]*\\).*/\\1/p" /proc/$(pidof logd)/status'))
def fill(e): sh(e, 'i=0; while [ $i -lt 600 ]; do i=$((i+1)); echo "fill $i abcdefghijklmnopqrstuvwxyz abcdefghijklmnopqrstuvwxyz"; done | logger -t fill; sleep 2', 120)
def readers(e, n, times=40):
    """n loops of logread side by side -> how many of their reads came back without the last message"""
    sh(e, 'logger -t mark here; sleep 1; rm -f /tmp/r.*'); p = pid(e)
    sh(e, 'for p in $(seq %d); do (m=0; for i in $(seq %d); do logread 2>/dev/null | grep -q "mark: here" || m=$((m+1)); done; echo $m > /tmp/r.$p) & done; wait' % (n, times), 600)
    return sum(int(x) for x in sh(e, 'cat /tmp/r.*').split()), pid(e) == p
if __name__ == '__main__':
    image(); e = setup(); ok('logd runs', pid(e).isdigit(), pid(e)); ok('messages of the start are there', int(sh(e, 'logread | wc -l')) > 50); fill(e)
    readers(e, 1, 5); a, m = fds(e), rss(e)
    for n in (1, 3, 8): r, same = readers(e, n); ok('%d readers at once, 40 times each: none empty, logd goes on' % n, r == 0 and same, '%d without the message, same process: %s' % (r, same))
    time.sleep(2); b, k = fds(e), rss(e); ok('every connection is closed again, no memory lost', b == a and k - m < 300, 'files %d -> %d, %d -> %d KiB' % (a, b, m, k))
    sh(e, '(logread -f > /tmp/follow &); sleep 2; (i=0; while [ $i -lt 100 ]; do i=$((i+1)); logger -t during "message $i"; done; : > /tmp/done) & sleep 1'); r, same = readers(e, 3, 20); sh(e, 'while [ ! -e /tmp/done ]; do sleep 1; done; sleep 2', 120)
    n = int(sh(e, 'grep -c "during: message" /tmp/follow')); ok('readers, a follower and a writer at once: nothing lost', r == 0 and same and n == 100, '%d without the message, follower got %d of 100' % (r, n)); sh(e, 'killall logread; sleep 1')
    ok('logread -l and -e', sh(e, 'logread -l 3 | wc -l') == '3' and sh(e, 'logread -e "message 100" | wc -l') == '1')
    sh(e, '/etc/init.d/log restart; sleep 3; logger -t again back; sleep 1'); ok('restart of the service', sh(e, 'logread -e "again: back" | wc -l') == '1')
    # what runs while logd is restarted: a follower, and the service for 2.4 GHz with a stand-in driver that does not answer; it writes one line about 40 s later
    sh(e, '/etc/init.d/be85-radio24 stop; mkdir -p /tmp/n/ath0; echo wifi0 > /tmp/n/ath0/parent; echo 5 > /tmp/n/ath0/ifindex; mkfifo /tmp/cmd37; (logread -f > /tmp/follow2 &); sleep 2; logger -t before one; (NET=/tmp/n COUNTERS=/tmp/cmd37 WINDOW=1 SETTLE=1 AGAIN=1 /usr/libexec/be85/radio24 > /dev/null 2>&1 &); sleep 2')
    f, p = sh(e, 'pidof logread'), pid(e); sh(e, '/etc/init.d/log restart; sleep 6; logger -t after two; sleep 2', 90); g = sh(e, 'cat /tmp/follow2'); ok('a running logread -f goes on after a restart of logd', sh(e, 'pidof logread') == f and pid(e) != p and 'before: one' in g and 'after: two' in g, g[-300:])
    sh(e, 'i=0; until logread | grep -q "left alone until the next boot" || [ $i -ge 45 ]; do i=$((i+1)); sleep 2; done; sleep 1', 200); n = sh(e, 'logread -e "be85: 2.4 GHz is left alone" | wc -l; grep -c "be85: 2.4 GHz is left alone" /tmp/follow2').split(); ok('be85-radio24, started before it, writes to the new logd', n == ['1', '1'], n); sh(e, 'killall logread')
    # with the old one some readers wait for ever: count what three loops have got after a minute
    sh(e, 'mv /sbin/logd.old /sbin/logd; /etc/init.d/log restart; sleep 3'); fill(e); sh(e, 'logger -t mark here; sleep 1; : > /tmp/got'); p = pid(e)
    n = int(sh(e, 'for p in 1 2 3; do (for i in $(seq 15); do logread 2>/dev/null | grep -q "mark: here" && echo >> /tmp/got; done) > /dev/null 2>&1 & done; sleep 60; wc -l < /tmp/got', 120)); ok('for comparison, logd of 23.05.5 fails this', n < 45 and pid(e) != p, '%d of 45 reads good, same process: %s' % (n, pid(e) == p))
    e.kill(); os._exit(0)
