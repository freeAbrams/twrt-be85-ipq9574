#!/bin/bash
# Refreshes patches/0003-be85-boot2.patch from src-stock and src-boot2.  The recovery web page is not part of it: web/ is copied
# into the tree as failsafe/ by build-boot2.sh.
cd "$(dirname "$0")"
for f in include/configs/ipq9574.h board/qca/arm/common/board_init.c board/qca/arm/common/fdt_fixup.c board/qca/arm/common/Makefile board/qca/arm/ipq9574/ipq9574.c \
  board/qca/arm/ipq9574/Makefile Makefile arch/arm/cpu/armv7/qca/common/smem.c common/cmd_ubi.c common/console.c common/main.c net/net.c \
  drivers/net/ipq9574/ipq9574_edma.c board/qca/arm/ipq9574/be85_boot2.c board/qca/arm/ipq9574/be85_entry.S configs/be85_boot2_defconfig; do
  diff -uN --label src-stock/$f --label src-boot2/$f src-stock/$f src-boot2/$f; done > patches/0003-be85-boot2.patch
wc -l patches/0003-be85-boot2.patch
