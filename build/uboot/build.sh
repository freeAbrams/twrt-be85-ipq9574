#!/bin/bash
# usage: build.sh <source copy dir>   builds IPQ9574 U-Boot with the TP-Link-equivalent toolchain
set -e
W=$(cd "$(dirname "$0")" && pwd); cd "$1"
export STAGING_DIR=$W/../../toolchains/openwrt-19.07.10-arm-gcc7.5/staging_dir PATH=$W/tcwrap:$PATH SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1779266892}
X="make CROSS_COMPILE=arm-openwrt-linux-muslgnueabi-"
$X mrproper >/dev/null 2>&1; rm -f dtb_combined* u-boot u-boot.*
$X ${DEFCONFIG:-ipq9574_defconfig} > cfg.log 2>&1
$X -j1 > build.log 2>&1 || { tail -5 build.log; echo BUILD FAILED; exit 1; }
ls -la u-boot.bin
