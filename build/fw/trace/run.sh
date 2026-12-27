#!/bin/sh
# replay the stock bring-up inside a throw-away container; usage: run.sh <wireless config>
mkdir -p /etc/profile.d /fs/module /tmp/sysinfo /var/run/hostapd /var/lock /fs/class/ieee80211/mld-phy0 /fs/class/ieee80211/phy1 /fs/class/ieee80211/phy2 /fs/class/ieee80211/phy3 /fs/class/net/mld-wifi0/phy80211
cp -r /trace/root/lib/wifi /lib/; cp -r /trace/root/ini /; cp "$1" /etc/config/wireless; cp /trace/root/etc/profile.d/* /etc/profile.d/; cp /trace/root/sbin/wifi.stock /sbin/wifi; chmod +x /sbin/wifi
i=0; for a in 02:be:85:00:00:6a 02:be:85:00:00:6b 02:be:85:00:00:6c; do d=/fs/class/net/wifi$i; mkdir -p $d/phy80211 $d/device; cp /trace/live/wifi$i/* $d/; echo $a > $d/address; echo wifi$i > $d/ifalias; i=$((i+1)); echo phy$i > $d/phy80211/name; done
echo 02:00:00:00:00:99 > /fs/class/net/mld-wifi0/address; echo mld-phy0 > /fs/class/net/mld-wifi0/phy80211/name
echo ap-al02-c4 > /tmp/sysinfo/board_name; echo "Qualcomm Technologies, Inc. IPQ9574/AP-AL02-C4" > /tmp/sysinfo/model
touch /etc/config/wifi /etc/config/repacd /tmp/group-info; printf "config qcacfg80211 'config'\n\toption enable '1'\n" > /etc/config/qcacfg80211
printf "config interface 'lan'\n\toption type 'bridge'\n\toption proto 'static'\n" > /etc/config/network
ln -sf /trace/bin/uname /bin/uname; for t in iw wlanconfig cfg80211tool hostapd_cli wpa_cli hostapd iwpriv iwconfig; do ln -sf /trace/bin/stub /usr/sbin/$t; done; ln -sf /trace/bin/stub /sbin/ifconfig
export PATH=/trace/bin:$PATH; rm -rf /trace/out/*; : > /trace/out/calls.log
sh /sbin/wifi reload_legacy > /trace/out/stdout.log 2> /trace/out/stderr.log
cp /var/run/hostapd-*.conf /var/run/wpa_supplicant-*.conf /trace/out/ 2>/dev/null; chown -R 1000:1000 /trace/out
