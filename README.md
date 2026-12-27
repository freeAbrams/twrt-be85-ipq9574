# twrt: OpenWrt for the TP-Link Deco BE85 V2 (IPQ9574)

English | [简体中文](README.zh-CN.md)

twrt stands for "TP's WRT". It puts the OpenWrt 23.05.5 userspace and LuCI on the TP-Link Deco BE85 V2 and keeps the stock kernel, Wi-Fi and network drivers, so tri-band Wi-Fi 7, MLO and hardware offload all work.

> **Flashing is at your own risk.** This has been done on the **Deco BE85 V2 with stock firmware 1.3.0** only. Do not use these images on hardware versions V1 or V3, or on the BE800 or HB810.

## What you get

- **OpenWrt with LuCI**: Wi-Fi is configured in LuCI as usual, including 320 MHz, 160 MHz, WPA3 and MLO, with Japanese or US radio data.
- **uboot2**: our own second boot loader stage in the second firmware slot. **The stock U-Boot is not changed by a single byte**; hold reset at power-on and you still get the stock recovery page.
- **Recovery page**: hold WPS at power-on, connect a computer with a cable and open `http://192.168.0.1`. Update the firmware, back up any partition, read the boot log, type commands. A file is checked first and written only after you confirm.
- **The stock firmware stays in the first slot**, so you can always go back.
- **Emulator**: runs the complete boot chain of the BE85 on a PC (stock U-Boot, uboot2, kernel, system) with emulated flash and network card. Nearly every change is tested there first.

## Status

| Part | State |
|---|---|
| 2.4 GHz, 5 GHz 160 MHz, 6 GHz 320 MHz, MLO | works on hardware |
| 10G fiber port, 2.5G ports, hardware offload, fans | works on hardware |
| Measured speed | about 3.3-3.6 Gbit/s to a phone on 6 GHz with 320 MHz, more than 2.1 Gbit/s to an iPhone with 160 MHz |
| First version of uboot2 and its recovery page | works on hardware |
| New recovery page (from 20261227-r2) | tested in the emulator only |
| Router mode, PPPoE, MAP-E (fleth) | not tested on hardware |
| 10G copper port (`eth2`) | not tested |

Known problems:
- The uhttpd of OpenWrt 23.05.5 has a [serious hole, GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv). Keep LuCI away from people you do not trust.
- The Wi-Fi driver, the kernel and the packet engine modules are closed or prebuilt files of the stock firmware and stay at its version.

## Installation

1. The stock firmware gives no root access. Open SSH with [`tutorial/deco85-ssh-tutorial.tar.gz`](tutorial/) (in Chinese).
2. Follow [docs/install.md](docs/install.md): back up, write the trial image, and keep it once you know that it works.

Updates, recovery and the way back to the stock firmware are described there too.

## Contents

| Path | Content |
|---|---|
| `build/uboot/` | patches for uboot2; `web/` is the recovery page (lwIP, HTTP server, HTML) |
| `build/boot2/` | image packer and tests of uboot2 |
| `build/emu/` | the QEMU machine `be85` |
| `build/fw/` | the OpenWrt firmware: configuration, driver scripts, packaging, tests |
| `build/nandraw/`, `fw-analysis/scripts/` | tools to read the raw flash and to analyse the stock firmware |
| `docs/` | installation and build instructions |

To build it yourself, see [docs/building.md](docs/building.md).

## License

The code in this repository is released under the **GPL-2.0** (see `LICENSE`); the U-Boot and kernel related parts are GPL anyway. Exceptions and third-party sources are listed in [NOTICE.md](NOTICE.md): lwIP is BSD licensed, and **the TP-Link and Qualcomm files inside the images are not part of this project and not covered by the GPL**. They belong to their owners.

This project is not affiliated with TP-Link, Qualcomm or OpenWrt.

## Thanks

- [1980490718/u-boot-2016](https://github.com/1980490718/u-boot-2016): network stack, DHCP handling and look of the recovery page
- [OpenWrt](https://openwrt.org/), [lwIP](https://savannah.nongnu.org/projects/lwip/), [luci-app-fleth](https://github.com/makeding/luci-app-fleth)
