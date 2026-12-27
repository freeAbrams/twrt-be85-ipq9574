#!/bin/bash
# Build the BE85 root file system and update package.
#   ./build.sh            full build, writes to out/ (see README.md): root.sqfs, be85-openwrt.itb, be85-install.itb, be85-slot.ubi, be85-trial.ubi
# Needs: ./sdk ./ib ./dl ./src (see README.md), ../boot2/out/{uboot2,linux}.itb
set -e
cd "$(dirname "$0")"; D=$PWD; O=$D/out; ROOT=$O/root; HOSTBIN=$D/ib/staging_dir/host/bin; VER=${VER:-$(date +%Y%m%d)}
mkdir -p $O $D/feed
[ -e $O/bin/libiwinfo.so.20261216 ] || pkg/build-c.sh > $O/build-c.log 2>&1
python3 pkg/kmods.py > $O/kmods.log
python3 pkg/mkfeed.py $D/feed
python3 pkg/luci-patch.py src/luci/modules/luci-mod-network/htdocs/luci-static/resources/view/network/wireless.js $O/wireless.js
cat > $O/opkg.conf <<C
dest root /
option cache_dir $D/dl/opkg
arch all 100
arch aarch64_generic 200
src local file://$D/feed
src/gz openwrt_core https://downloads.openwrt.org/releases/23.05.5/targets/armsr/armv8/packages
src/gz openwrt_base https://downloads.openwrt.org/releases/23.05.5/packages/aarch64_generic/base
src/gz openwrt_luci https://downloads.openwrt.org/releases/23.05.5/packages/aarch64_generic/luci
src/gz openwrt_packages https://downloads.openwrt.org/releases/23.05.5/packages/aarch64_generic/packages
C
export VER O ROOT HOSTBIN D
fakeroot bash -eu pkg/rootfs.sh
S=$(stat -c %s $O/root.sqfs); L=$(((S + 126975) / 126976)); echo "root.sqfs $S bytes = $L blocks (limit for power-safe updates: 147)"
# the normal update leaves the boot loader alone: there is only one copy of it
cd $D/../boot2; python3 pack.py package $O/be85-openwrt.itb out/linux.itb $O/root.sqfs "" "$VER"
python3 pack.py package $O/be85-install.itb out/linux.itb $O/root.sqfs out/uboot2.itb "$VER"
for t in slot trial; do python3 pack.py $t $O/be85-$t.ubi out/uboot2.itb out/linux.itb $O/root.sqfs; done
cd $O; sha256sum be85-*.itb be85-*.ubi | tee sha256sums
