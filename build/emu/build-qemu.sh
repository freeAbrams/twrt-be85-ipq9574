#!/bin/bash
# Adds the BE85 machine to the QEMU tree and builds qemu-system-aarch64 and the EL3 monitor.
set -e
H=$(cd "$(dirname "$0")" && pwd); R=$H/../..; Q=$R/toolchains/qemu/qemu-10.1.0; O=$R/toolchains/qemu/build
X=$(ls -d $R/toolchains/openwrt-23.05.5-aarch64/*/toolchain*/bin)/aarch64-openwrt-linux-
cmp -s $H/machine/be85.c $Q/hw/arm/be85.c || cp $H/machine/be85.c $Q/hw/arm/be85.c
grep -q be85.c $Q/hw/arm/meson.build || sed -i "s/^arm_ss.add(when: 'CONFIG_ARM_VIRT', if_true: files('virt.c'))/&\narm_ss.add(when: 'CONFIG_BE85', if_true: files('be85.c'))/" $Q/hw/arm/meson.build
grep -q 'config BE85' $Q/hw/arm/Kconfig || sed -i '1i config BE85\n    bool\n    default y\n    depends on TCG \&\& AARCH64\n    select ARM_GIC\n' $Q/hw/arm/Kconfig
ninja -C $O qemu-system-aarch64 | tail -3
export STAGING_DIR=$R/toolchains
${X}gcc -c -o $H/machine/monitor.o $H/machine/monitor.S
${X}ld -Ttext=0x4a600000 -o $H/machine/monitor.elf $H/machine/monitor.o && ${X}objcopy -O binary $H/machine/monitor.elf $H/machine/monitor.bin
ls -la $H/machine/monitor.bin
