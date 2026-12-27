"""Wi-Fi in the virtual machine: real netifd, handler and QCA hostapd on simulated radios; a client joins every network."""
from vm import *
CFG = r'''
for r in 0 1 2; do uci set wireless.radio$r.disabled=0; done
uci set wireless.radio0.htmode=HE20; uci set wireless.radio0.channel=6; uci set wireless.radio1.htmode=HE80; uci set wireless.radio2.htmode=HE80; uci set wireless.radio2.channel=37
uci set wireless.default_radio0.ssid=psk; uci set wireless.default_radio0.encryption=psk2; uci set wireless.default_radio0.key=testkey12
uci set wireless.default_radio1.ssid=mixed; uci set wireless.default_radio1.encryption=sae-mixed; uci set wireless.default_radio1.key=testkey12; uci set wireless.default_radio1.ieee80211r=1
uci set wireless.default_radio2.ssid=six; uci set wireless.default_radio2.encryption=sae; uci set wireless.default_radio2.key=testkey12
uci set wireless.g=wifi-iface; uci set wireless.g.device=radio1; uci set wireless.g.mode=ap; uci set wireless.g.network=lan; uci set wireless.g.ssid=guest; uci set wireless.g.encryption=none; uci set wireless.g.isolate=1
uci commit wireless; wifi reload'''
NET = {'psk': ('2437', 'key_mgmt=WPA-PSK psk="testkey12"'), 'mixed': ('5180', 'key_mgmt=SAE sae_password="testkey12" ieee80211w=2'), 'guest': ('5180', 'key_mgmt=NONE'), 'six': ('6135', 'key_mgmt=SAE sae_password="testkey12" ieee80211w=2')}
def setup():
    e = VM(); watch(e, 'vm.log'); booted(login(e)); return e
if __name__ == '__main__':
    e = setup(); ok('hostapd and wpa_supplicant run', len(sh(e, 'pidof hostapd wpa_supplicant').split()) == 2, sh(e, 'ps w | grep global | grep -v grep'))
    for l in CFG.strip().split('\n'): sh(e, l, 100)
    sh(e, 'sleep 35', 100); st = sh(e, 'ubus call network.wireless status | jsonfilter -e "@.*.up" -e "@.*.interfaces[*].ifname" | tr "\\n" " "'); ok('all radios up', st.count('true') == 3 and st.count('ath') == 4, st)
    # netifd kills the scripts that still take the radios down, the next ones must not wait for them for ever
    sh(e, '/etc/init.d/network restart; sleep 45', 150); st = sh(e, 'ubus call network.wireless status | jsonfilter -e "@.*.up" -e "@.*.interfaces[*].ifname" | tr "\\n" " "'); br = sh(e, 'ls /sys/class/net/br-lan/brif | grep -c ath'); lk = sh(e, 'ps w | grep -cE "[l]ock /var/lock/qca-wlan|[f]lock 9"')
    ok('all radios up after a network restart', st.count('true') == 3 and st.count('ath') == 4 and br == '4' and lk == '0', '%s| in the bridge: %s, waiting for the lock: %s' % (st, br, lk))
    print(sh(e, 'for i in $(ls /var/run/hostapd | grep ath); do hostapd_cli -i $i status | grep -E "^(state|ssid|bss|channel|freq)" | tr "\\n" " "; echo; done; brctl show; logread | grep -E "qca-wlan|hostapd|netifd: radio" | tail -25', 100))
    for ssid, (freq, sec) in NET.items():
        sh(e, "printf 'ctrl_interface=/tmp/sta\\nsae_pwe=2\\nnetwork={\\nssid=\"%s\"\\nscan_freq=%s\\n%s\\n}\\n' > /tmp/sta.conf" % (ssid, freq, sec.replace(' ', '\\n')))
        sh(e, 'ip link set wlan0 up; rm -rf /tmp/sta; (PATH=/usr/libexec/qca:$PATH; wpa_supplicant -B -i wlan0 -c /tmp/sta.conf -f /tmp/sta.log) > /dev/null; sleep 12', 60)
        r = sh(e, 'wpa_cli -p /tmp/sta -i wlan0 status | grep -E "wpa_state|key_mgmt|ssid" | tr "\\n" " "; iwinfo | grep -A1 -i xx; i=$(grep -lx "ssid=%s" /var/run/hostapd-ath*.conf | sed "s/.*hostapd-//;s/.conf//"); ubus call hostapd.$i get_clients | grep -c authorized' % ssid)
        ok('client joins ' + ssid, 'wpa_state=COMPLETED' in r, r.replace('\n', ' | ')[:200]); sh(e, 'wpa_cli -p /tmp/sta -i wlan0 terminate > /dev/null; sleep 2')
    if '--keep' in sys.argv:
        print('running', flush=True)
        while e.p.poll() is None: e.pump(1)
    e.kill(); os._exit(0)
