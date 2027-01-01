#!/bin/bash
# Downloads and unpacks everything build.sh needs that is not under version control.  Existing files are kept.
set -e
D=$(cd "$(dirname "$0")/.." && pwd); B=https://downloads.openwrt.org/releases/23.05.5; mkdir -p $D/dl $D/x $D/src
get() { [ -s "$D/dl/$2" ] || curl -fsSL --retry 3 -o "$D/dl/$2" "$B/$1"; }
sum() { echo "$1  $D/dl/$2" | sha256sum -c --quiet; }
IB=targets_armsr_armv8_openwrt-imagebuilder-23.05.5-armsr-armv8.Linux-x86_64.tar.xz; SDK=openwrt-sdk-23.05.5-armsr-armv8_gcc-12.3.0_musl.Linux-x86_64.tar.xz
get targets/armsr/armv8/${IB#targets_armsr_armv8_} $IB; sum af89b96dfd1b370197a907774d97be1732a0c8cb7c58f0048b86e477e287c2b4 $IB
get targets/armsr/armv8/$SDK $SDK; sum 8a6008388911dfaa10789c1266c0bc7166576d898b6764da7471b4df66abc55e $SDK
get targets/x86/64/openwrt-23.05.5-x86-64-rootfs.tar.gz openwrt-23.05.5-x86-64-rootfs.tar.gz; sum 383311300e1fd796f5a39bf09ad87bcedec61a7f09263f79cd1352757a3573a9 openwrt-23.05.5-x86-64-rootfs.tar.gz
get packages/aarch64_generic/base/Packages.gz packages_aarch64_generic_base_Packages.gz
[ -d $D/ib/staging_dir ] || { mkdir -p $D/ib; tar xJf $D/dl/$IB -C $D/ib --strip-components=1; }
[ -d $D/sdk/staging_dir ] || { mkdir -p $D/sdk; tar xJf $D/dl/$SDK -C $D/sdk --strip-components=1; }
[ -s $D/x/base.idx ] || zcat $D/dl/packages_aarch64_generic_base_Packages.gz > $D/x/base.idx
# hostapd.sh of OpenWrt, for the handler tests in trace/
[ -e $D/x/hc/lib/netifd/hostapd.sh ] || { mkdir -p $D/x/hc; f=$(awk '$1=="Package:"{q=$2} q=="hostapd-common"&&/^Filename/{print $2}' $D/x/base.idx)
  curl -fsSL -o $D/x/hc/h.ipk $B/packages/aarch64_generic/base/$f; tar xzOf $D/x/hc/h.ipk ./data.tar.gz | tar xz -C $D/x/hc; }
# sources, at the revisions of 23.05.5; iwinfo is newer (Wi-Fi 7) and gets the QCA station data, logd of ubox a correction
while read -r name rev; do
  [ -d $D/src/$name ] || { git clone -q https://git.openwrt.org/project/$name.git $D/src/$name; git -C $D/src/$name checkout -q $rev
    [ $name != iwinfo ] || git -C $D/src/$name apply $D/pkg/iwinfo-qca.patch
    [ $name != ubox ] || git -C $D/src/$name apply $D/pkg/ubox-logd.patch; }
done <<L
libubox 75a3b870
ubus f787c97b
uci 5781664d
libnl-tiny bc92a280
rpcd c07ab2f9
ubox 4c7b720b
iwinfo fddb8642
luci 3d39e8c38cfa276d5cdfad7105dbf47933eaed4f
L
# automatic MAP-E / DS-Lite for Japan (MIT licence)
[ -d $D/src/fleth ] || { git clone -q https://github.com/makeding/luci-app-fleth $D/src/fleth; git -C $D/src/fleth checkout -q e32e7f3a0dbe25b01eb9b13a4ef6a1c82136c5d1
  git -C $D/src/fleth apply $D/pkg/fleth.patch; }
echo "sources ready"
