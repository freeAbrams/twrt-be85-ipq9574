"""The service that mends 2.4 GHz (usr/libexec/be85/radio24) with stand-ins for the driver, in small containers with the shell of OpenWrt 23.05 (image be85/owrt-x86).
The stand-in radio counts frames like the real one: "good", "bad", "idle" = nobody connected, "masked" = bad under many frames of the neighbours;
with little traffic: "quiet" = good, "low" = bad, "hidden" = bad, but the neighbours make it look good."""
import subprocess, sys, os, time, tempfile, shutil
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); ok = lambda n, c, x='': print(('PASS ' if c else 'FAIL ') + n, '' if c else x, flush=True) or c
RADIO = r'''
mkdir -p /n/ath0 /n/ath01 /n/ath1 /s /var/lock /var/run; echo wifi0 | tee /n/ath0/parent > /n/ath01/parent; echo wifi1 > /n/ath1/parent; echo 10 > /n/ath0/ifindex; echo 11 > /n/ath01/ifindex; echo 12 > /n/ath1/ifindex
o=1000; c=1000; n=1000; r=1000
while :; do
	case "$(cat /s/mode)" in good) o=$((o+300)); c=$((c+60)); n=$((n+45)); r=$((r+280));; bad) o=$((o+4000)); c=$((c+1300)); n=$((n+12)); r=$((r+200));;
		idle) c=$((c+60)); r=$((r+90));; masked) o=$((o+4000)); c=$((c+1300)); n=$((n+12)); r=$((r+1500));;
		quiet) o=$((o+9)); c=$((c+30)); r=$((r+9));; low) o=$((o+40)); c=$((c+40)); r=$((r+3));; hidden) o=$((o+14)); c=$((c+35)); r=$((r+12));; esac
	{ for i in 0 1 2 3 4 5 6 7; do case $i in 0) v=$r;; 1) v=$c;; *) v=0;; esac; echo "rx_pkt_cnt[$i] =$v"; done; echo "rx_pkt_cnt_ext[0] =5"; for i in 0 1 2 3 4 5 6 7 8 9; do case $i in 0) v=$o;; 1) v=$c;; 2) v=$n;; *) v=0;; esac; echo "tx_pkt_cnt[$i] =$v"; done; } > /s/cmd37.new; mv /s/cmd37.new /s/cmd37
	sleep 1
done'''
# each call takes the next line of /s/draws: what the radio is after this reset
TOOL = r'''#!/bin/sh
echo "$(cut -d. -f1 /proc/uptime) $*" >> /s/resets
[ -e /s/hang ] && { trap "" TERM HUP INT; sleep 1000; }
d=$(head -n1 /s/draws); sed -i 1d /s/draws; [ -n "$d" ] && echo "$d" > /s/mode
exit 0'''
# the devices answer while the radio is in one of the states in /s/answers
PING = '#!/bin/sh\ngrep -qxE "$(cat /s/answers)" /s/mode\n'
class Box:
    def __init__(self, name, mode, draws=()):
        self.c = 'r24-' + name; subprocess.run(['docker', 'rm', '-f', self.c], capture_output=True)
        subprocess.run(['docker', 'run', '-d', '--rm', '--name', self.c, '--network', 'none', '--memory', '64m', '-v', H + '/../files/usr/libexec/be85:/b:ro', 'be85/owrt-x86:23.05.5', 'sleep', '900'], check=True, capture_output=True)
        self.sh('mkdir -p /s; echo %s > /s/mode; printf "%s" > /s/draws; : > /s/resets; cat > /usr/sbin/cfg80211tool; chmod +x /usr/sbin/cfg80211tool; rm -f /usr/bin/logger' % (mode, ''.join(d + '\\n' for d in draws)), TOOL)
        self.sh('cat > /usr/bin/logger; chmod +x /usr/bin/logger', '#!/bin/sh\nshift 2; echo "$*" >> /s/log\n')
        self.sh('echo none > /s/answers; cat > /usr/sbin/ping; chmod +x /usr/sbin/ping', PING)
        self.sh('cat > /s/radio.sh', RADIO); self.bg('sh /s/radio.sh'); time.sleep(2)
    def sh(self, c, inp=None): return subprocess.run(['docker', 'exec', '-i', self.c, 'sh', '-c', c], input=inp, capture_output=True, text=True, timeout=120).stdout.strip()
    def bg(self, c): subprocess.run(['docker', 'exec', '-d', self.c, 'sh', '-c', c], check=True)
    def service(self, **o): o = {**dict(WINDOW=4, SETTLE=1, AGAIN=3, SLOW=8, ASK=1, RETURN=12), **o}; self.bg('RUN=/var/run/q NET=/n COUNTERS=/s/cmd37 %s exec /bin/sh /b/radio24' % ' '.join("%s='%s'" % x for x in o.items())); time.sleep(1)
    def state(self): return dict(l.split('=') for l in self.sh('cat /var/run/q/radio24').split('\n') if '=' in l)
    def until(self, s, t=60):
        end = time.time() + t
        while time.time() < end:
            if self.state().get('state') == s: return True
            time.sleep(0.5)
        return False
    def resets(self): return len([l for l in self.sh('cat /s/resets').split('\n') if l])
    def free(self, lock): return self.sh('(exec 7> /var/lock/%s; flock -n 7 && echo free)' % lock) == 'free'
    def info(self): return self.state(), 'resets %d' % self.resets(), self.sh('cat /s/log'), self.sh('ps | grep "[r]adio24"')
    def end(self): subprocess.run(['docker', 'rm', '-f', self.c], capture_output=True)
def good(b): b.service(); ok('a good radio is left alone', b.until('good') and (time.sleep(14) or b.resets() == 0) and b.state()['state'] == 'good', b.info())
def cured(b): b.service(); ok('bad, one reset, good', b.until('bad') and b.until('good') and b.resets() == 1 and b.state()['resets'] == '1' and 'reset 1' in b.sh('cat /s/log') and 'good again' in b.sh('cat /s/log'), b.info())
def third(b): b.service(); ok('bad, good after the third reset', b.until('good', 90) and b.resets() == 3, b.info())
def never(b):
    b.service(REST=40); a = b.until('gave-up', 120) and b.resets() == 5; time.sleep(20); ok('always bad: five resets, then a rest', a and b.resets() == 5 and b.state()['state'] == 'gave-up' and b.state()['reason'] == 'resting', b.info())
    a = b.until('bad', 60) and b.until('gave-up', 120) and b.resets() == 10; time.sleep(70); ok('after the rest five more, then none: ten in an hour', a and b.resets() == 10 and b.state()['state'] == 'gave-up', b.info())
    b.sh('kill $(ps | grep "/b/[r]adio24" | awk "{print \\$1}")'); time.sleep(1); b.service(REST=40); time.sleep(30); ok('a restart of the service does not forget them', b.resets() == 10 and b.state()['state'] == 'gave-up', b.info())
    b.sh('echo good > /s/mode'); ok('given up, then good by itself: seen, no reason left', b.until('good', 60) and b.resets() == 10 and b.state()['reason'] == '', b.info())
def moment(b): b.service(WINDOW=6); time.sleep(3); b.sh('echo good > /s/mode'); time.sleep(20); ok('bad for a moment only: no reset', b.resets() == 0 and b.state()['state'] == 'good', b.info())
def nobody(b):
    b.service(); time.sleep(40); s = b.state()['state']; b.sh('echo bad > /s/mode'); ok('nobody connected: not known, no reset', s == 'unknown', b.info())
    ok('the first clients come and the radio is bad: mended', b.until('good', 60) and b.resets() == 1, b.info())
def masked(b): b.service(); time.sleep(18); s, n = b.state()['state'], b.resets(); b.sh('echo bad > /s/mode'); ok('hidden by the neighbours: not known, mended later', s == 'unknown' and n == 0 and b.until('good', 60) and b.resets() == 1, b.info())
def busy(b):
    b.bg('exec 7> /var/lock/qca-wlan; flock 7; sleep 25'); b.service(); a = b.until('bad', 30); time.sleep(8); n = b.resets(); ok('a radio goes up or down: no reset, no waiting', a and n == 0, b.info()); ok('and mended afterwards', b.until('good', 60) and b.resets() == 1, b.info())
def hang(b):
    b.sh(': > /s/hang'); b.service(); a = b.until('bad', 30); time.sleep(3); held = not b.free('qca-wlan'); ok('the reset does not end: given up', a and b.until('gave-up', 40), b.info())
    ok('the radios are not blocked by it', held and b.free('qca-wlan') and b.free('be85-radio24'), b.info()); b.sh('kill $(pidof -x radio24) 2>/dev/null; kill $(ps | grep "/b/[r]adio24" | awk "{print \\$1}")'); time.sleep(1); b.sh('rm /s/hang'); b.service(); time.sleep(20)
    s = b.state(); time.sleep(35); t = b.state(); ok('no reset any more, also after a restart of the service, and the file says why', b.resets() == 1 and t['state'] == 'gave-up' and t['reason'] == 'stopped-until-boot:reset-hangs' and t['since'] == s['since'] and t['seen'] != s['seen'], b.info())
def silent(b):
    b.sh('kill $(ps | grep "[r]adio.sh" | awk "{print \\$1}"); rm /s/cmd37; mkfifo /s/cmd37'); b.service(WINDOW=1); ok('the driver does not answer: given up, and the file says why', b.until('gave-up', 90) and b.resets() == 0 and b.free('be85-radio24') and b.state()['reason'] == 'stopped-until-boot:driver-does-not-answer', b.info())
def double(b): b.sh('kill $(ps | grep "[r]adio.sh" | awk "{print \\$1}"); cat /s/cmd37 /s/cmd37 > /s/x; mv /s/x /s/cmd37'); b.service(); time.sleep(16); ok('text of two readers at once: not known', b.state()['state'] == 'unknown' and b.resets() == 0, b.info())
def crash(b):
    b.service(); a = b.until('bad', 30); b.sh('kill -9 $(ps | grep "/b/[r]adio24" | awk "{print \\$1}")'); time.sleep(12); f = b.free('qca-wlan') and b.free('be85-radio24'); b.service(); ok('the service dies in the middle: locks free, the next one goes on', a and f and b.until('good', 60), b.info())
def restart(b):
    b.service(WINDOW=8); time.sleep(6); b.sh('echo 30 > /n/ath0/ifindex; echo good > /s/mode'); time.sleep(5); s = b.state(); ok('the radio starts again during a round: judged anew, no reset', s['state'] == 'unknown' and b.until('good', 40) and b.resets() == 0, b.info())
def other(b):
    b.bg('exec 7> /var/lock/be85-radio24; flock 7; sleep 20'); b.service(); time.sleep(14); ok('the other program is at work: nothing done, still alive', b.resets() == 0 and int(b.sh('cut -d. -f1 /proc/uptime')) - int(b.state()['seen']) <= 60, b.info()); ok('and taken over afterwards', b.until('good', 60) and b.resets() == 1, b.info())
def alive(b):
    b.service(SLOW=300); b.until('good'); time.sleep(75); age = int(b.sh('cut -d. -f1 /proc/uptime')) - int(b.state()['seen']); ok('"seen" is renewed during the slow look (%d s old)' % age, age <= 60, b.info())
def quiet(b): b.service(); ok('good with little traffic: good, no reset', b.until('good') and (time.sleep(60) or b.resets() == 0) and b.state()['state'] == 'good', b.info())
def low(b): b.service(); ok('bad with little traffic: mended', b.until('bad', 60) and b.until('good', 60) and b.resets() == 1, b.info())
def hidden(b):
    b.sh('echo quiet > /s/answers'); b.service(HOSTS='192.0.2.1 192.0.2.2'); end = time.time() + 120
    while b.resets() == 0 and time.time() < end: time.sleep(0.5)
    ok('bad, but hidden by the neighbours, and no device answers: mended', b.sh('cat /s/mode') == 'quiet' and b.until('good', 60) and 'no answer from 192.0.2.1 192.0.2.2' in b.sh('cat /s/log'), b.info())
    time.sleep(40); ok('the devices are back: no second reset', b.resets() == 1 and b.state()['state'] == 'good', b.info())
def nohosts(b): b.service(); time.sleep(70); ok('the same without mend24_hosts: no reset', b.resets() == 0 and 'no answer' not in b.sh('cat /s/log'), b.info())
def gone(b):
    b.service(HOSTS='192.0.2.1'); a = b.until('gave-up', 200) and b.resets() == 3; time.sleep(40); ok('devices that stay away: three resets, then given up', a and b.resets() == 3 and b.state()['state'] == 'gave-up' and b.state()['reason'] == 'devices-silent', b.info())
    b.sh('echo quiet > /s/answers'); ok('they answer again: good', b.until('good', 90) and b.resets() == 3, b.info())
def theirs(b): b.service(HOSTS='192.0.2.1'); time.sleep(60); ok('no device answers, but the radio is surely good: no reset', b.resets() == 0 and b.state()['state'] == 'good', b.info())
def away(b):
    b.sh('echo quiet > /s/answers'); b.service(HOSTS='192.0.2.1 192.0.2.2', WINDOW=2); time.sleep(90); a = b.state()['state']; b.sh('echo none > /s/answers'); time.sleep(75)
    ok('devices answer for a while, then lose their power: no reset', a == 'good' and b.resets() == 0 and b.state()['state'] == 'good', b.info())
def again(b):
    b.service(REST=1000); a = b.until('gave-up', 120); b.sh('echo good > /s/mode'); a = a and b.until('good', 60) and b.resets() == 5; b.sh('echo bad > /s/mode'); ok('given up, good, bad again within the rest: the file says bad, mended again', a and b.until('bad', 40) and (time.sleep(6) or b.resets() > 5), b.info())
def both(b):
    b.service(REST=1000, HOSTS='192.0.2.1'); a = b.until('gave-up', 120) and b.state()['reason'] == 'resting'; b.sh('echo hidden > /s/mode'); end = time.time() + 200
    while b.state().get('reason') != 'devices-silent' and time.time() < end: time.sleep(1)
    s = b.state(); ok('given up for another reason: the file says the new one', a and s['state'] == 'gave-up' and s['reason'] == 'devices-silent' and b.resets() == 8, b.info())
CASES = [(good, 'good', ()), (cured, 'bad', ('good',)), (third, 'bad', ('bad', 'bad', 'good')), (never, 'bad', ()), (moment, 'bad', ()), (nobody, 'idle', ('good',)), (masked, 'masked', ('good',)), (busy, 'bad', ('good',)), (hang, 'bad', ()),
         (silent, 'good', ()), (double, 'bad', ()), (crash, 'bad', ('good', 'good')), (restart, 'bad', ()), (other, 'bad', ('good',)), (alive, 'good', ()),
         (quiet, 'quiet', ()), (low, 'low', ('quiet',)), (hidden, 'hidden', ('quiet',)), (nohosts, 'hidden', ()), (gone, 'quiet', ()), (theirs, 'good', ()), (away, 'quiet', ()), (again, 'bad', ()), (both, 'bad', ())]
def one(c):
    f, mode, draws = c; b = Box(f.__name__, mode, draws)
    try: f(b)
    except Exception as x: ok(f.__name__, False, repr(x)[-300:])
    finally: b.end()
if __name__ == '__main__':
    a = sys.argv[1:]
    with ThreadPoolExecutor(5) as ex: list(ex.map(one, [c for c in CASES if not a or c[0].__name__ in a]))
