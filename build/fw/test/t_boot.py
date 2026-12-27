"""First boot, services, board data, network defaults, confirmation of the start."""
from fwlib import *
import threading
img = fresh('fw1', SLOT); e = Emu(img, 'fw1'); t0 = time.time()
threading.Thread(target=lambda: [(open(FW + 'live.log', 'w').write('%d s\n' % (time.time() - t0) + e.log), time.sleep(5)) for _ in range(1000)], daemon=True).start()
try: booted(login(e))
except Exception as x: print(e.log[-6000:]); e.kill(); print(str(x)[:200]); os._exit(1)
print('booted after %d s' % (time.time() - t0))
for c in ('cat /tmp/sysinfo/*', 'cat /proc/cmdline', 'uptime', 'mount | grep -E " (/|/rom|/overlay) "', 'uci show network; uci show dhcp.lan', 'ip -br link', 'brctl show', 'cat /etc/config/wireless /etc/config/be85', 'netstat -ltn', 'ubus list | tr "\\n" " "', 'ubus call be85 status', 'ubus call system board', 'for f in 11ax sae owe wps wep; do hostapd -v$f && echo $f; done', 'ls -la /var/run/hostapd /var/run/wpa_supplicantglobal', 'iptables -S | head -20', 'free', 'cat /etc/fw_env.config', 'opkg list-installed | wc -l', 'cat /tmp/qca-wifi.state; ls /tmp/qcn9224',
          'lsmod | wc -l; dmesg | grep -iE "unknown symbol|error|fail|oops|bug" | head -40', 'ps w | grep -vE "\\[|ps w"', 'fw_printenv', 'logread | tail -60'):
    print('$', c); print(sh(e, c, 200)); print(flush=True)
open(FW + 'boot.log', 'w').write(e.log); e.kill(); os._exit(0)
