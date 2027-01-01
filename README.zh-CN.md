# TWRT

[English](README.md) | 简体中文

TP-Link Deco BE85 V2（IPQ9574）的 OpenWrt 23.05.5。TWRT 就是 TP 的 WRT。

内核还是 TP 原厂的 5.4.213（QSDK 12.5），无线驱动（qca-wifi）和 PPE 模块也是原厂的，只有用户空间换成了 OpenWrt。[原因在下面](#为什么不用主线内核qsdk)。

全新安装后是路由模式：LAN 地址 192.168.1.1，WAN 在 10G 电口。预装了 WireGuard、UPnP（默认关）、网络唤醒、iperf3 和 tcpdump，LuCI 有中英日三种语言。

原厂 U-Boot 没动过。它从 slot 1 加载另一个 U-Boot（这里叫 uboot2），再由 uboot2 启动 OpenWrt。原厂固件还在 slot 0，可以切回去。

**只支持 Deco BE85 V2，从原厂 1.3.0（Build 26090112）刷。** 不要升级原厂固件，1.3.1 起镜像加密。目前只在一台机器上跑过。V1、V3、BE800、HB810 都不要刷，刷砖自负。

## 能用吗

真机测过，当 AP 用：

- 2.4G
- 5G，160 MHz
- 6G，320 MHz
- WPA2、WPA3
- MLO，5G + 6G
- 日本 / 美国区域，请遵守所在区域的功率规定
- LuCI
- 10G SFP+
- 2.5G 电口
- PPE 硬件转发
- 风扇控制，LuCI 页面和 `fan` 命令
- 恢复页：刷机、备份分区、终端

6G 测速：320 MHz 3.3 到 3.6 Gbps（8gen3），160 MHz 2.1 Gbps（iPhone Duo）。

2.5G 电口是在 1G 速率下测的。驱动就是原厂的，没动过。跑 2.5G 遇到问题请提 issue。

2.4G 大约每启动五次有一次不正常：只剩 802.11b 的低速率能用，设备反复掉线。固件里有个服务会检查，发现了就重置 2.4G，直到正常为止，已连接的设备不会掉线。不想用可以关掉：

```sh
uci set be85.radio.mend24=0; uci commit be85; /etc/init.d/be85-radio24 restart
```

没测过：

- 2.4G 这个服务还没遇到过真正的故障。它用的重置方法单独测过，有效
- 路由模式：NAT、防火墙、PPPoE、MAP-E（[fleth](https://github.com/makeding/luci-app-fleth)）
- 10G 电口。我这台两个 10G 电口都是坏的 :( 实在没法测，你的能用的话告诉我一声

23.05.5 的 uhttpd 有漏洞（[GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)），局域网里不用登录就能拿到 root。OpenWrt 25.12.7 才修，这里还没修，不要开放到公网和访客网络。

## 为什么不用主线内核/QSDK

qca-wifi 和 PPE 模块是编译好的 .ko，只能配原厂内核。用原厂驱动，三个频段现在就能跑满频宽，MLO 也有，转发走 PPE，不占 CPU。

无线芯片只认 TP 签过名的固件，TP 的公钥哈希烧在芯片的 fuse 里。在开发用的这台 V2 上，三个射频报出来的哈希都等于 TP 固件里根证书的 SHA-256。别人贴的 [BE85 V1](https://github.com/openwrt/openwrt/pull/22708#issuecomment-4170118668) 和 [BE800](https://github.com/openwrt/openwrt/pull/20373#issuecomment-3991030235) 的 fuse 内容里也是同一个哈希，而且 `SECURE_BOOT0_AUTH_EN` 是 1。想看自己的机器，运行 `cat /sys/bus/mhi/devices/mhi0/oem_pk_hash`，第一行应该是 `0x756b1284`。

锁的只是芯片固件，不管驱动。目前已有的 QSDK 驱动与 TP 的固件不匹配，无法驱动，所以沿用原厂的 qca-wifi。

主线的 ath12k 也得用 TP 的固件，高通的[加载不了](https://github.com/openwrt/openwrt/pull/22708#issuecomment-4171234257)。换上 TP 的固件再打个补丁，ath12k 在 BE800 和 GE800 上已经能跑（[openwrt#26162](https://github.com/openwrt/openwrt/pull/26162)）。BE85 V1 还差一些（[openwrt#22708](https://github.com/openwrt/openwrt/pull/22708)），按作者自己的记录，SFP+ 还没做，5G 信号很差，6G 没测，2026 年 8 月之后没再更新。

代价是内核停在 5.4。

## 安装

原厂没有 root，先照 [tutorial/deco85-ssh-tutorial.tar.gz](tutorial/) 开 SSH。原理是 ksmbd 的符号链接能穿到根目录，覆盖 /tmp 里的 LuCI 缓存，让 LuCI 以 root 执行里面的 Lua。开好以后看 [docs/install.zh-CN.md](docs/install.zh-CN.md)。

第一次刷 [Releases](https://github.com/freeAbrams/twrt-be85-ipq9574/releases) 里的 `be85-trial.ubi`，它只启动一次 OpenWrt，拔电重插就回到原厂。先看看好不好用，再决定留不留。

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

## 反馈

有问题提 [issue](https://github.com/freeAbrams/twrt-be85-ipq9574/issues)，请带上硬件版本和原厂固件版本。

## 许可

GPL-2.0。镜像里还有 TP-Link 和高通的二进制，那些归他们，不是 GPL，见 [NOTICE.md](NOTICE.md)。

恢复页基于 [1980490718/u-boot-2016](https://github.com/1980490718/u-boot-2016)。
