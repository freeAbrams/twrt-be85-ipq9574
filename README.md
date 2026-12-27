# TWRT

English | [简体中文](README.zh-CN.md)

OpenWrt 23.05.5 for the TP-Link Deco BE85 V2 (IPQ9574). TWRT is short for TP's WRT.

The kernel is still TP-Link's 5.4.213 (QSDK 12.5), and so are the Wi-Fi driver (qca-wifi) and the PPE modules. Only the userspace is OpenWrt. [Here is why.](#why-not-mainline-or-qsdk)

TP-Link's U-Boot is not touched. It loads a second U-Boot from slot 1 (called uboot2 here), which then boots OpenWrt. The stock firmware stays in slot 0 and you can boot back into it.

**Deco BE85 V2 only, coming from stock 1.3.0 (Build 26090112).** Don't update the stock firmware, images are encrypted from 1.3.1 on. This has run on exactly one unit. Don't flash it on a V1, V3, BE800 or HB810. If you brick yours, that's on you.

## Does it work?

Tested on hardware, as an AP:

- 2.4G
- 5G, 160 MHz
- 6G, 320 MHz
- WPA2, WPA3
- MLO, 5G + 6G
- JP / US region, stay within the power limits of the region you are in
- LuCI
- 10G SFP+
- 2.5G RJ45, at 1G speed
- PPE hardware offload
- Fan control
- Recovery page: flashing, partition backup, console

Speed on 6G: 3.3 to 3.6 Gbps at 320 MHz (Snapdragon 8 Gen 3), 2.1 Gbps at 160 MHz (iPhone Duo).

Not tested:

- NAT, firewall, PPPoE, MAP-E ([fleth](https://github.com/makeding/luci-app-fleth))
- 10G RJ45

uhttpd in 23.05.5 has a hole ([GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)) that gives root to anyone on the LAN, no login needed. OpenWrt fixed it in 25.12.7. It's not fixed here yet, so don't expose LuCI to the internet or a guest network.

## Why not mainline or QSDK?

qca-wifi and the PPE modules are prebuilt .ko files that only work with the stock kernel. With the stock driver all three bands run at full width today, MLO included, and the PPE forwards the traffic instead of the CPU.

The generic QSDK driver doesn't work. TP-Link blew a fuse in the radio chips, so they only take firmware signed by TP-Link, and that firmware needs the matching driver version.

ath12k on mainline hits the same wall. Qualcomm's firmware doesn't start, it has to come out of the stock image. People have tried on the BE85 ([openwrt#22708](https://github.com/openwrt/openwrt/pull/22708)) and the BE800 ([openwrt#20373](https://github.com/openwrt/openwrt/pull/20373)). By the BE85 author's own notes SFP+ is missing, 5G signal is very poor and 6G is untested, and the PR hasn't moved since August 2026.

The price is a kernel stuck on 5.4.

## Installing

Stock has no root shell. Get SSH first with [tutorial/deco85-ssh-tutorial.tar.gz](tutorial/) (Chinese). It works because ksmbd follows a symlink to the root directory. That lets you overwrite the LuCI cache in /tmp, and LuCI runs the Lua in it as root. Then follow [docs/install.md](docs/install.md).

Flash `be85-trial.ubi` from [Releases](https://github.com/freeAbrams/twrt-be85-ipq9574/releases) first. It boots OpenWrt once. Pull the plug and you're back on stock, so have a look around before you decide to keep it.

## Recovery

Hold WPS while plugging in the power, connect a PC to an RJ45 port (SFP+ is dead in the boot loader) and open http://192.168.0.1. You can flash an image, dump partitions, read the boot log and run U-Boot commands.

Hold reset instead and you get TP-Link's own recovery page. That one works even if everything in slot 1 is broken.

## Source

```
build/uboot   uboot2 patches, recovery page in web/
build/boot2   image packer, uboot2 tests
build/emu     QEMU machine for the BE85
build/fw      the OpenWrt part
docs          install and build notes
```

The QEMU machine boots the unmodified stock firmware from a NAND dump, down to the flash controller. Most of this was written against it, including the tests that cut the power in the middle of an update.

There is no one-command build. You need TP-Link's GPL tarball and a few files from your own unit, see [docs/building.md](docs/building.md).

## Feedback

Open an [issue](https://github.com/freeAbrams/twrt-be85-ipq9574/issues) and include your hardware version and stock firmware version.

## License

GPL-2.0. The images also contain TP-Link and Qualcomm binaries. Those belong to them and are not GPL, see [NOTICE.md](NOTICE.md).

The recovery page is based on [1980490718/u-boot-2016](https://github.com/1980490718/u-boot-2016).
