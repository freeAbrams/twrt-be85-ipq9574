# twrt: OpenWrt for the TP-Link Deco BE85 V2 (IPQ9574)

OpenWrt 23.05.5 userspace and LuCI on the stock kernel and drivers of the TP-Link Deco BE85 V2, so tri-band Wi-Fi 7, MLO and hardware offload work.

> **At your own risk.** Used on one hardware version only: **Deco BE85 V2 with stock firmware 1.3.0**. The images are not for V1, V3, BE800 or HB810.

- **uboot2**, a second boot loader stage in the second firmware slot. The stock U-Boot is never modified; its recovery page (hold reset at power-on) stays available.
- **Recovery page**: hold WPS at power-on, connect a computer, open `http://192.168.0.1`. Firmware update with a check before writing, backup of every partition, boot log, console.
- The **stock firmware stays** in the first slot.
- An **emulator** (QEMU machine `be85`) runs the complete boot chain including flash and network card; nearly everything is tested there first.

State: Wi-Fi on all bands, MLO, 10G fiber, 2.5G ports, offload and fans work on hardware. The new recovery page (from 20261227-r2) has been tested in the emulator only.
Router mode, PPPoE, MAP-E and the 10G copper port are untested on hardware. The uhttpd of OpenWrt 23.05.5 has a serious hole ([GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)): keep LuCI away from people you do not trust.

Installation (Chinese): [docs/install.md](docs/install.md). Building: [docs/building.md](docs/building.md).

License: GPL-2.0, exceptions in [NOTICE.md](NOTICE.md). The TP-Link and Qualcomm files inside the images are not part of this project and not covered by the GPL.
Not affiliated with TP-Link, Qualcomm or OpenWrt.
