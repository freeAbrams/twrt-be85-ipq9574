# Third-party parts

| Part | Where | License |
|---|---|---|
| U-Boot 2016.01, Qualcomm QSDK 12 version as published by TP-Link for the Deco BE85 | not in this repository, only patches in `build/uboot/patches/`; the complete source of the released uboot2 is attached to each release | GPL-2.0+ |
| lwIP 2.2 | `build/uboot/web/lwip/`, notice in `COPYING` there | BSD-3-Clause |
| DHCP message handling, lwIP port and look of the recovery page, from github.com/1980490718/u-boot-2016 | `build/uboot/web/` | GPL-2.0+ |
| OpenWrt 23.05.5 packages | in the images; sources at openwrt.org | mostly GPL-2.0, see the packages |
| luci-app-fleth by makeding | in the images, patch in `build/fw/pkg/fleth.patch` | MIT |
| Dropbear | in `tutorial/deco85-ssh-tutorial.tar.gz` | MIT style |

## Files that belong to TP-Link and Qualcomm
The images contain files taken unchanged from the stock firmware 1.3.0: the Linux 5.4.213 kernel and its modules, the Wi-Fi driver, radio firmware, hostapd and helper
programs. They are **not** part of this project and **not** licensed under its GPL. Kernel and other GPL parts of the stock firmware: source from TP-Link's GPL code center
(https://www.tp-link.com/support/gpl-code/). The images exist only so that owners of this device can run them on it.
