# called by build.sh under fakeroot: packages + files/ -> root.sqfs
case "${ROOT:?}" in "${D:?}/out/root") ;; *) echo "refusing to work in $ROOT"; exit 1;; esac
rm -rf "${D:?}/out/root"; mkdir -p $ROOT/tmp $ROOT/etc $D/dl/opkg $ROOT/usr/lib/opkg
# the destination is in opkg.conf only: named twice, opkg writes the status file through two handles and loses entries
op() { IPKG_NO_SCRIPT=1 IPKG_INSTROOT=$ROOT TMPDIR=$ROOT/tmp $HOSTBIN/opkg -f $O/opkg.conf --offline-root $ROOT --force-postinstall --add-arch all:100 --add-arch aarch64_generic:200 "$@"; }
op update > $O/opkg.log 2>&1 || { tail -5 $O/opkg.log; exit 1; }
# ours first: once installed they satisfy the kmod-*, iw, iwinfo ... dependencies of everything else
op install libc kernel be85-kernel be85-vendor be85-wifi >> $O/opkg.log 2>&1 || { tail -30 $O/opkg.log; exit 1; }
op install $(grep -v '^#' pkg/packages.txt) >> $O/opkg.log 2>&1 || { grep -vE '^(Installing|Configuring|Downloading|Updated)' $O/opkg.log | tail -30; exit 1; }
grep -iE 'cannot|error|conflict|not found|clash' $O/opkg.log | head || true
cp -a files/. $ROOT/
mkdir -p $ROOT/lib/be85; cp $D/../../fw-analysis/live-20261226/profile.d/* $ROOT/lib/be85/; sed -i 's#/etc/profile.d#/lib/be85#g' $ROOT/usr/sbin/load_phy_fw		# port and PHY description read from the unit
install -m 755 $O/bin/logd $ROOT/sbin/logd		# the one of 23.05.5 crashes when several programs read the log at once, pkg/ubox-logd.patch
cp $O/wireless.js $ROOT/www/luci-static/resources/view/network/wireless.js; chown -R 0:0 $ROOT
sed -i "s/^DISTRIB_DESCRIPTION=.*/DISTRIB_DESCRIPTION='OpenWrt 23.05.5 for Deco BE85 ($VER)'/; s#^DISTRIB_TARGET=.*#DISTRIB_TARGET='be85/generic'#" $ROOT/etc/openwrt_release
echo "$VER" > $ROOT/etc/be85-version
python3 pkg/mklmo.py pkg/po.zh $ROOT/usr/lib/lua/luci/i18n/be85.zh-cn.lmo
mkdir -p $ROOT/usr/libexec/qca
cp $D/../../fw-analysis/be85-stock-1.3.0/rootfs/usr/sbin/qca-hapd-supp $ROOT/usr/libexec/qca/
chmod 755 $ROOT/usr/libexec/qca/qca-hapd-supp; ln -sf qca-hapd-supp $ROOT/usr/libexec/qca/hostapd; ln -sf qca-hapd-supp $ROOT/usr/libexec/qca/wpa_supplicant
# console of this board; cnssdaemon wants /data
sed -i '/askfirst/d' $ROOT/etc/inittab; echo 'ttyMSM0::askfirst:/usr/libexec/login.sh' >> $ROOT/etc/inittab
ln -s /tmp/data $ROOT/data
rm -f "${ROOT:?}"/etc/hotplug.d/ieee80211/10-wifi-detect
# ujail cannot drop capabilities that kernel 5.4 does not know, ntpd would not start; without this file it runs without the jail
rm -f "${ROOT:?}"/etc/capabilities/ntpd.json
mkdir -p $ROOT/etc/rc.d $ROOT/proc $ROOT/sys $ROOT/dev $ROOT/overlay $ROOT/rom $ROOT/mnt $ROOT/root
(cd $ROOT; for s in ./usr/lib/opkg/info/*.postinst; do IPKG_INSTROOT=$ROOT bash $s > /dev/null 2>> $O/postinst.log || echo "postinst $s failed"; done
 for s in ./etc/init.d/*; do if grep -q '#!/bin/sh /etc/rc.common' $s; then IPKG_INSTROOT=$ROOT bash ./etc/rc.common $s enable 2>> $O/postinst.log || true; fi; done)
# leftovers of the installation, inside the build directory only
find "${ROOT:?}/tmp" "${ROOT:?}/usr/lib/opkg/lists" -mindepth 1 -delete 2> /dev/null || true
find "${ROOT:?}/usr/lib/opkg/info" -name '*.postinst*' -delete
chmod 1777 $ROOT/tmp
rm -f "${O:?}/root.sqfs"; mksquashfs $ROOT $O/root.sqfs -comp xz -b 1M -no-xattrs -noappend -no-progress -quiet > /dev/null
ls $ROOT/etc/rc.d | tr '\n' ' '; echo; du -sh $ROOT | cut -f1
