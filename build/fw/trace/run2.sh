#!/bin/sh
# runs the real netifd with the new handler; usage: run2.sh <wireless config>
i=0; mkdir -p /fs/class/net /var/run/hostapd /var/lock /tmp/sysinfo; for a in 02:be:85:00:00:6a 02:be:85:00:00:6b 02:be:85:00:00:6c; do d=/fs/class/net/wifi$i; mkdir -p $d/phy80211; cp /trace/live/wifi$i/* $d/; echo $a > $d/address; i=$((i+1)); echo phy$i > $d/phy80211/name; done
echo 02:be:85:00:00:68 > /tmp/sysinfo/be85_mac
for t in iw wlanconfig cfg80211tool wifitool hostapd_cli wpa_cli; do rm -f /usr/sbin/$t; ln -s /trace/bin/stub2 /usr/sbin/$t; done
printf '#!/bin/sh\ncase "$1" in -v*) exit 0;; esac\n' > /usr/sbin/hostapd; chmod +x /usr/sbin/hostapd
cp /trace/hc/lib/netifd/hostapd.sh /lib/netifd/; mkdir -p /lib/netifd/wireless; sed -e 's#/sys/class/net#/fs/class/net#g' -e 's#\[ -S \$HOSTAPD_GLOBAL \] && \[ -S \$SUPPLICANT_GLOBAL \]#true#' /trace/files/lib/netifd/wireless/mac80211.sh > /lib/netifd/wireless/mac80211.sh; chmod +x /lib/netifd/wireless/mac80211.sh
cp "$1" /etc/config/wireless
cat > /etc/config/network <<'N'
config device
	option name 'br-lan'
	option type 'bridge'
	option bridge_empty '1'
config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '192.168.1.1'
	option netmask '255.255.255.0'
N
rm -rf /trace/out2/*; : > /trace/out2/calls.log
/sbin/ubusd & sleep 1; /sbin/logd & /sbin/netifd > /trace/out2/netifd.log 2>&1 & sleep 2; ubus call network reload; wifi up
for k in $(seq 1 60); do sleep 1; ubus call network.wireless status > /trace/out2/status.json; grep -q '"pending": true' /trace/out2/status.json || break; done
sleep 1; ubus call network.wireless status > /trace/out2/status.json; logread > /trace/out2/syslog.log; cp /var/run/hostapd-*.conf /var/run/wpa_supplicant-*.conf /var/run/hostapd-*.maclist /trace/out2/ 2>/dev/null; brctl show > /trace/out2/bridge.txt 2>&1
[ -n "$2" ] && { : > /trace/out2/calls-down.log; mv /trace/out2/calls.log /trace/out2/calls-up.log; wifi down; sleep 4; mv /trace/out2/calls.log /trace/out2/calls-down.log; }
chown -R 1000:1000 /trace/out2
