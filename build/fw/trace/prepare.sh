#!/bin/bash
# Fills trace/root (stock Wi-Fi scripts, adapted to a fake /sys under /fs) and imports the x86 OpenWrt container image.
# trace/live (answers for the stub tools) is read from the unit, see README.md; neither directory is under version control.
set -e
W=$(cd "$(dirname "$0")" && pwd); D=$W/../../..; S=$D/fw-analysis/be85-stock-1.3.0/rootfs; L=$D/fw-analysis/live-20261226
mkdir -p $W/root/lib $W/root/sbin $W/root/etc/profile.d $W/bin $W/out $W/live
cp -r $S/lib/wifi $W/root/lib/; cp $S/sbin/wifi $W/root/sbin/wifi.stock; cp -r $S/ini $W/root/; cp $L/profile.d/* $W/root/etc/profile.d/; chmod -R u+rwX $W/root
grep -rlE '/sys/' $W/root/lib/wifi | xargs sed -i -E 's#/sys/(class/net|module|class/ieee80211|kernel|firmware/devicetree|bus)#/fs/\1#g'
sed -i -E 's/^local //' $W/root/sbin/wifi.stock $W/root/lib/wifi/*.sh		# newer ash refuses "local" outside a function
for t in iw wlanconfig cfg80211tool cfg80211tool_mesh iwpriv iwconfig ifconfig hostapd_cli wpa_cli hostapd wpa_supplicant brctl ip insmod modprobe rmmod \
  nvrammanager getfirm isMobile devmem sysctl lock hyctl tc ethtool wifitool athssd exttool acfg_tool icm iface-mgr start-stop-daemon killall repacd vlan \
  ebtables qldtool wifi_hw_mode ubus logger dmesg pktlogconf thermaltool athdiag; do ln -sf stub $W/bin/$t; done
docker image inspect be85/owrt-x86:23.05.5 > /dev/null 2>&1 || docker import $W/../dl/openwrt-23.05.5-x86-64-rootfs.tar.gz be85/owrt-x86:23.05.5
