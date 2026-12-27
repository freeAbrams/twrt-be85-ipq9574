#!/bin/bash
# usage: emu.sh <nand image> [extra -M options, comma separated] [seconds] ; console on stdin/stdout
H=$(cd "$(dirname "$0")" && pwd)
exec timeout ${3:-120} $H/../../toolchains/qemu/build/qemu-system-aarch64 -M be85,nand=$1${2:+,$2} -bios $H/machine/monitor.bin \
  -display none -monitor none -serial stdio -no-reboot
