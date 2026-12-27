#!/bin/bash
# Test root file system: official OpenWrt 23.05.5 armsr rootfs, BE85 console, fw_printenv from the stock firmware, a boot report on the console.
# usage: mktestroot.sh <out.sqfs> [version text] [extra padding MiB]
set -e
H=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf $T' EXIT
export H T V=${2:-A} PADM=${3:-0} OUT=$(realpath -m "$1")
fakeroot bash -e <<'F'
mkdir $T/r; tar xzf $H/in/openwrt-23.05.5-armsr-armv8-rootfs.tar.gz -C $T/r
install -m 755 $H/in/fw_printenv $T/r/usr/sbin/fw_printenv; ln -sf fw_printenv $T/r/usr/sbin/fw_setenv
cd $T/r; rm -rf lib/modules/*
sed -i '/askfirst/d' etc/inittab; echo 'ttyMSM0::askfirst:/usr/libexec/login.sh' >> etc/inittab
echo "$V" > etc/be85-test-version
cat > usr/sbin/be85-report <<'X'
#!/bin/sh
exec > /dev/console 2>&1
# settings volumes of the second stage, wherever UBI put them
for v in /sys/class/ubi/ubi*_*; do n=$(cat $v/name); d=/dev/${v##*/}; case $n in ubootenv) A=$d;; ubootenv2) B=$d;; esac; done
printf '%s 0x0 0x4000 0x1f000 1\n%s 0x0 0x4000 0x1f000 1\n' $A $B > /tmp/fw_env.config
echo "REPORT version $(cat /etc/be85-test-version)"
echo "REPORT cmdline $(cat /proc/cmdline)"
sed 's/^/REPORT mtd /' /proc/mtd
for m in /sys/class/mtd/mtd[0-9] /sys/class/mtd/mtd[0-9][0-9]; do [ -e $m ] && echo "REPORT flags $(cat $m/name) $(cat $m/flags)"; done
for v in /sys/class/ubi/ubi*_*; do echo "REPORT ubivol ${v##*/} $(cat $v/name) $(cat $v/reserved_ebs)"; done
mount | grep -E ' (/|/rom|/overlay) ' | sed 's/^/REPORT mount /'
n=$(cat /root/boots 2>/dev/null || echo 0); n=$((n+1)); echo $n > /root/boots; sync
echo "REPORT boots-on-overlay $n"
echo "REPORT overlay $(df -k /overlay | tail -1)"
fw_printenv -c /tmp/fw_env.config 2>&1 | sed 's/^/REPORT env /'
[ -e /root/noconfirm ] || { fw_setenv -c /tmp/fw_env.config bootcount && echo "REPORT confirmed"; }
echo "REPORT end"
X
chmod 755 usr/sbin/be85-report
printf '/usr/sbin/be85-report &\nexit 0\n' > etc/rc.local
[ "$PADM" = 0 ] || head -c ${PADM}M /dev/urandom > usr/lib/padding.bin
rm -f $OUT; mksquashfs $T/r $OUT -comp xz -b 1M -no-xattrs -noappend -no-progress -quiet > /dev/null
F
ls -la $OUT
