#!/bin/bash
# Creates tcwrap/: the OpenWrt 19.07.10 ARM toolchain under the names TP-Link's build expects.  gcc reports the compiler
# revision TP-Link used, so that the version string embedded in U-Boot has the same bytes.
set -e
W=$(cd "$(dirname "$0")" && pwd); P=arm-openwrt-linux-muslgnueabi
T=$(cd "$W/../../toolchains/openwrt-19.07.10-arm-gcc7.5/staging_dir/toolchain-arm_cortex-a7+neon-vfpv4_gcc-7.5.0_musl_eabi/bin" && pwd)
mkdir -p "$W/tcwrap"
for f in "$T/$P"-*; do
  n=${f##*/}; { echo '#!/bin/sh'
  [ "$n" != $P-gcc ] || printf '%s\n' '# report the compiler revision TP-Link used, so the embedded version string has the same bytes' \
    "if [ \"\$*\" = \"--version\" ]; then exec $f --version | sed 's/r11427-9ce6aa9d8d/r0-f7d9452/'; fi"
  echo "exec $f \"\$@\""; } > "$W/tcwrap/$n"; chmod 755 "$W/tcwrap/$n"
done
