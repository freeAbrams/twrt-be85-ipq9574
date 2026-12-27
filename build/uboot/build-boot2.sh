#!/bin/bash
# Build the BE85 second stage and its FIT.  usage: build-boot2.sh [source tree] [output]
set -e
W=$(cd "$(dirname "$0")" && pwd); S=$W/${1:-src-boot2}
export DTB_GZ_EPOCH=1 DEFCONFIG=be85_boot2_defconfig SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(date +%s)}
rm -rf $S/failsafe; cp -r $W/web $S/failsafe; python3 $W/web/mkpages.py $W/web/html $S/failsafe/pages.c      # recovery web page
$W/build.sh $S && python3 $W/../boot2/pack.py uboot2 $S/u-boot.bin ${2:-$W/../boot2/out/uboot2.itb}
