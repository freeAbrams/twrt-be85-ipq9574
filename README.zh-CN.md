# TWRT

[English](README.md) | 简体中文

TP-Link Deco BE85 V2（IPQ9574）的 OpenWrt 23.05.5。TWRT 就是 TP 的 WRT。

内核还是 TP 原厂的 5.4.213，无线驱动（qca-wifi）和 PPE 模块也是原厂的，只有用户空间换成了 OpenWrt。[原因在下面](#为什么留着原厂内核和-qca-wifi)。

原厂 U-Boot 没动过。它从 slot 1 加载另一个 U-Boot（这里叫 uboot2），再由 uboot2 启动 OpenWrt。原厂固件还在 slot 0，可以切回去。

**只支持 Deco BE85 V2，从原厂 1.3.0 刷。** 目前只在一台机器上跑过。V1、V3、BE800、HB810 都不要刷，刷砖自负。

## 能用吗

当 AP 用，这些是好的：

- 2.4G，5G 160 MHz，6G 320 MHz
- SFP+ 10G，PPE 硬件转发，风扇控制
- 2.5G 口，不过对面插的是 1G 网卡
- 6G 测速：320 MHz 的手机 3.3 到 3.6 Gbps，iPhone 2.1 Gbps 出头
- 恢复页：上传 45 MB/s，备份整片闪存 15 秒
- MLO 能连，但唯一一台真正双链路同时跑的手机，速度反而不如只连 6G

这些还没在真机上试过：

- 路由模式、PPPoE、MAP-E（带了 [fleth](https://github.com/makeding/luci-app-fleth)）
- 10G 电口

23.05.5 的 uhttpd 有个洞，能打开 LuCI 的人就能拿到 root（[GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)）。这里还没修，别让外人碰到 LuCI。

## 为什么留着原厂内核和 qca-wifi

qca-wifi 和 PPE 那几个模块是编译好的 .ko，只能配这个内核用。换内核，这两样就都没了。

另一条路是主线内核加 ath12k，BE85 有人开了头：[openwrt#22708](https://github.com/openwrt/openwrt/pull/22708)。按作者自己的记录，SFP+ 还没做，5G 信号很差，6G 没测，2026 年 8 月之后也没再更新。用原厂驱动，三个频段现在就能跑满频宽，MLO 也有，转发走 PPE，不占 CPU。

另外 TP 的 WiFi 模组有锁。无线芯片里烧了 TP 自己的密钥，只认 TP 签过名的固件，ath12k 平时用的高通固件在上面起不来，BE85（见上面的 PR）和 BE800（[openwrt#20373](https://github.com/openwrt/openwrt/pull/20373)）都有人试过。锁的只是芯片固件，不管内核和驱动，所以 ath12k 还是有戏，只是固件得从原厂系统里拿。

代价是内核停在 5.4，TP 不更新它就不更新。哪天主线能用了，直接用主线就好。

## 安装

原厂没有 root，先照 [tutorial/deco85-ssh-tutorial.tar.gz](tutorial/) 开 SSH，再看 [docs/install.zh-CN.md](docs/install.zh-CN.md)。

第一次刷的镜像只会启动一次 OpenWrt，拔电重插就回到原厂。先看看好不好用，再决定留不留。

## 恢复

按住 WPS 上电，用网线把电脑接到电口（光口在引导程序里不通），打开 http://192.168.0.1。可以刷固件、备份分区、看启动日志、敲 U-Boot 命令。

按住 reset 上电进的是 TP 自己的恢复页，slot 1 全坏了也能用。

## 源码

```
build/uboot   uboot2 的补丁，恢复页在 web/
build/boot2   打包工具和 uboot2 的测试
build/emu     BE85 的 QEMU 机器
build/fw      OpenWrt 部分
docs          安装和编译说明
```

QEMU 机器能用闪存备份直接启动没改过的原厂固件，连闪存控制器都模拟了。大部分东西是对着它写的，更新到一半断电的测试也是在里面跑的。

没有一键编译。需要 TP 的 GPL 源码包，还要从自己机器上取几个文件，见 [docs/building.md](docs/building.md)（英文）。

## 许可

GPL-2.0。镜像里还有 TP-Link 和高通的二进制，那些归他们，不是 GPL，见 [NOTICE.md](NOTICE.md)。

恢复页基于 [1980490718/u-boot-2016](https://github.com/1980490718/u-boot-2016)。
