# Building

Linux x86-64, about 25 GB of disk space, Docker for the network and Wi-Fi tests.

Not in this repository, get them yourself:
- `gpl/be85-v1v2/`: TP-Link's GPL archive for the Deco BE85 V1/V2, unpacked (U-Boot is `src/12.1/qca/src/u-boot-2016`)
- `toolchains/openwrt-19.07.10-arm-gcc7.5/`: OpenWrt 19.07.10 toolchain for ARM Cortex-A7, for U-Boot
- `toolchains/openwrt-23.05.5-aarch64/`: OpenWrt 23.05.5 SDK, for the emulator's EL3 monitor
- `toolchains/qemu/`: QEMU 10.1.0 source and build directory
- from your own unit or its firmware image: `build/boot2/in/` (kernel, device tree, `fw_printenv`), `build/emu/run/stock.nand` (raw dump of the flash,
  65536 pages of 2112 bytes) and the vendor files read by `build/fw/pkg/stock.py`

Several scripts expect exactly these paths; there is no single command that fetches everything.

1. `build/uboot/mk-tcwrap.sh`. `build/uboot/src-stock` = TP-Link's U-Boot + patch 0001, `src-boot2` = `src-stock` + patch 0003. `build/uboot/build-boot2.sh`
2. `build/emu/build-qemu.sh`
3. `build/fw/pkg/prepare.sh`, `build/fw/build.sh`

The source of the uboot2 binary of a release, already patched, is attached to the release.

Tests: `build/boot2/run-all.sh` (boot loader, power cuts, recovery page) and `build/fw/test/`. Notes on design and traps: `build/boot2/README.md`, `build/fw/README.md`.

Never publish dumps of your unit: they contain calibration data, MAC addresses, device keys and Wi-Fi passwords.
