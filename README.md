# TWRT

English | [简体中文](README.zh-CN.md)

OpenWrt 23.05.5 for the TP-Link Deco BE85 V2 (IPQ9574). TWRT is short for TP's WRT.

The kernel is still TP-Link's 5.4.213, and so are the Wi-Fi driver (qca-wifi) and the PPE modules. Only the userspace is OpenWrt. [Here is why.](#why-keep-the-stock-kernel-and-qca-wifi)

TP-Link's U-Boot is not touched. It loads a second U-Boot from slot 1 (called uboot2 here), which then boots OpenWrt. The stock firmware stays in slot 0 and you can boot back into it.

**Deco BE85 V2 only, coming from stock 1.3.0.** This has run on exactly one unit. Don't flash it on a V1, V3, BE800 or HB810. If you brick yours, that's on you.

## Does it work?

Running as an AP:

- 2.4G, 5G at 160 MHz, 6G at 320 MHz
- SFP+ at 10G, PPE offload, fan control
- a 2.5G port, though the card on the other end was only 1G
- 3.3 to 3.6 Gbps on 6G with a 320 MHz phone, a bit over 2.1 Gbps with an iPhone
- the recovery page: 45 MB/s upload, a dump of the whole flash in 15 s
- MLO connects, but on the one phone that really uses both links it was slower than plain 6G

Not tried on real hardware:

- router mode, PPPoE, MAP-E ([fleth](https://github.com/makeding/luci-app-fleth) is included)
- the 10G RJ45 port

uhttpd in 23.05.5 has a hole that gives root to anyone who can reach LuCI ([GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)). It's not fixed here yet, so don't let strangers near it.

## Why keep the stock kernel and qca-wifi?

qca-wifi and the PPE modules are prebuilt .ko files made for exactly this kernel. Change the kernel and you lose both.

The other way is a mainline kernel with ath12k. Someone started that for the BE85 in [openwrt#22708](https://github.com/openwrt/openwrt/pull/22708). By the author's own notes SFP+ is missing, 5G signal is very poor and 6G is untested, and the PR hasn't moved since August 2026. With the stock driver all three bands run at full width today, MLO included, and the PPE forwards the traffic instead of the CPU.

The Wi-Fi modules are locked, too. TP-Link fused its own key into the radio chips, so they only take firmware signed by TP-Link. The Qualcomm firmware that ath12k normally uses doesn't start on them, neither on the BE85 (see the PR above) nor on the BE800 ([openwrt#20373](https://github.com/openwrt/openwrt/pull/20373)). The lock is on the chip firmware only, not on the kernel or the driver. ath12k can still work, but the firmware has to come out of the stock image.

The price is an old 5.4 kernel that only changes when TP-Link ships a new one. If the mainline port gets there one day, use that instead.

## Installing

Stock has no root shell. Get SSH first with [tutorial/deco85-ssh-tutorial.tar.gz](tutorial/) (Chinese), then follow [docs/install.md](docs/install.md).

The first image boots OpenWrt once. Pull the plug and you're back on stock, so have a look around before you decide to keep it.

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

## License

GPL-2.0. The images also contain TP-Link and Qualcomm binaries. Those belong to them and are not GPL, see [NOTICE.md](NOTICE.md).

The recovery page is based on [1980490718/u-boot-2016](https://github.com/1980490718/u-boot-2016).
