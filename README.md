# TWRT

English | [简体中文](README.zh-CN.md)

OpenWrt 23.05.5 for the TP-Link Deco BE85 V2 (IPQ9574). TWRT is short for TP's WRT.

The kernel is still TP-Link's 5.4.213 (QSDK 12.5), and so are the Wi-Fi driver (qca-wifi) and the PPE modules. Only the userspace is OpenWrt. [Here is why.](#why-not-mainline-or-qsdk)

A fresh install is a router: LAN is 192.168.1.1, WAN is the 10G RJ45 port. WireGuard, UPnP (off), Wake on LAN, iperf3 and tcpdump are preinstalled, LuCI speaks English, Chinese and Japanese.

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
- 2.5G RJ45
- PPE hardware offload
- Fan control, in LuCI and with the `fan` command
- Recovery page: flashing, partition backup, console

Speed on 6G: 3.3 to 3.6 Gbps at 320 MHz (Snapdragon 8 Gen 3), 2.1 Gbps at 160 MHz (iPhone Duo).

The 2.5G ports were tested with a 1G link. The driver is the stock one, unchanged. If 2.5G doesn't work on yours, open an issue.

About one start in five, 2.4G comes up with only the old 802.11b rates working, and devices keep dropping out. A service watches for this and resets the radio until it's good. Connected devices stay connected. To turn it off:

```sh
uci set be85.radio.mend24=0; uci commit be85; /etc/init.d/be85-radio24 restart
```

Not tested:

- The 2.4G service on a real failure. The reset it does was tested separately and works
- Router mode: NAT, firewall, PPPoE, MAP-E ([fleth](https://github.com/makeding/luci-app-fleth))
- 10G RJ45. Both of these ports are dead on my unit :( so I can't check them. If yours work, let me know

uhttpd in 23.05.5 has a hole ([GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)) that gives root to anyone on the LAN, no login needed. OpenWrt fixed it in 25.12.7. It's not fixed here yet, so don't expose LuCI to the internet or a guest network.

## Why not mainline or QSDK?

qca-wifi and the PPE modules are prebuilt .ko files that only work with the stock kernel. With the stock driver all three bands run at full width today, MLO included, and the PPE forwards the traffic instead of the CPU.

The radio chips only take firmware signed by TP-Link. TP-Link's key hash is fused into them: on the V2 this was built on, all three radios report the SHA-256 of the root certificate in TP-Link's firmware. The fuse dumps of a [BE85 V1](https://github.com/openwrt/openwrt/pull/22708#issuecomment-4170118668) and a [BE800](https://github.com/openwrt/openwrt/pull/20373#issuecomment-3991030235) show the same hash, with `SECURE_BOOT0_AUTH_EN` set. To check yours, run `cat /sys/bus/mhi/devices/mhi0/oem_pk_hash`. The first line should be `0x756b1284`.

The lock is on the chip firmware only, not on the driver. The QSDK drivers available today don't match TP-Link's firmware and can't drive the radios, so TWRT keeps the stock qca-wifi.

ath12k on mainline needs TP-Link's firmware too, Qualcomm's [doesn't load](https://github.com/openwrt/openwrt/pull/22708#issuecomment-4171234257). With it, and a patch, ath12k runs on the BE800 and GE800 ([openwrt#26162](https://github.com/openwrt/openwrt/pull/26162)). The BE85 V1 is not there yet ([openwrt#22708](https://github.com/openwrt/openwrt/pull/22708)): by the author's own notes SFP+ is missing, 5G signal is very poor and 6G is untested, and the PR hasn't moved since August 2026.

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
