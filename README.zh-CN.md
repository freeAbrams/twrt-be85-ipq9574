# twrt：TP-Link Deco BE85 V2（IPQ9574）的 OpenWrt

twrt 的意思是 “TP 的 WRT”。它把 OpenWrt 23.05.5 的用户空间和 LuCI 装到 TP-Link Deco BE85 V2 上，内核和 Wi-Fi、网络驱动沿用原厂固件，所以三频 Wi-Fi 7、MLO 和硬件转发都能用。

[English](README.md) | 简体中文

> **刷机有风险，请自行承担。** 只在 **Deco BE85 V2、原厂固件 1.3.0** 上做过。硬件版本 V1、V3、BE800、HB810 都不能用这里的镜像。

## 有什么

- **OpenWrt + LuCI**：Wi-Fi 在 LuCI 里正常设置，支持 320 MHz、160 MHz、WPA3、MLO，可以选日本或美国的射频参数。
- **uboot2**：自己的第二级引导程序，放在第 2 个系统分区里。**原厂 U-Boot 一个字节都不改**，按住 reset 上电仍然是原厂恢复页。
- **恢复页**：按住 WPS 上电，电脑用网线连上就能打开 `http://192.168.0.1`。可以更新固件、备份任意分区、看启动日志、输入命令。上传后先检查，确认了才写入。
- **原厂固件保留在第 1 个系统分区**，随时可以回去。
- **模拟器**：能在电脑上启动 BE85 的整条启动链（原厂 U-Boot、uboot2、内核、系统），还模拟了闪存和网卡，绝大多数改动都先在这里测。

## 状态

| 内容 | 情况 |
|---|---|
| 2.4G / 5G 160 MHz / 6G 320 MHz、MLO | 真机可用 |
| 10G 光口、2.5G 网口、硬件转发、风扇 | 真机可用 |
| 实测速度 | 6G 320 MHz 手机约 3.3–3.6 Gbit/s，iPhone（160 MHz）2.1 Gbit/s 以上 |
| 第一版 uboot2 和它的恢复页 | 真机可用 |
| 新恢复页（20261227-r2 起） | 目前只在模拟器里测过 |
| 路由模式、PPPoE、MAP-E（fleth） | 没有在真机上测过 |
| 10G 电口（`eth2`） | 没有测过 |

已知问题：
- OpenWrt 23.05.5 自带的 uhttpd 有[严重漏洞 GHSA-788h-w5m4-j5xv](https://github.com/openwrt/uhttpd/security/advisories/GHSA-788h-w5m4-j5xv)，不要让不信任的人访问 LuCI。
- 无线驱动、内核和 PPE 模块是原厂的闭源或预编译文件，只能跟着原厂版本走。

## 怎么装

1. 原厂固件没有开放 root，先按 [`tutorial/deco85-ssh-tutorial.tar.gz`](tutorial/) 拿到 SSH。
2. 按 [docs/install.zh-CN.md](docs/install.zh-CN.md) 备份、写入试用镜像、确认能用以后再长期使用。

以后更新、恢复和回到原厂的方法也在 `docs/install.zh-CN.md`。

## 目录

| 目录 | 内容 |
|---|---|
| `build/uboot/` | uboot2 的补丁；`web/` 是恢复页（lwIP、HTTP 服务器、网页） |
| `build/boot2/` | 打包工具和 uboot2 的测试 |
| `build/emu/` | QEMU 的 `be85` 机器 |
| `build/fw/` | OpenWrt 固件：配置、驱动脚本、打包、测试 |
| `build/nandraw/`、`fw-analysis/scripts/` | 读原始闪存和分析原厂固件的工具 |
| `docs/` | 安装说明和编译说明 |

自己编译见 [docs/building.md](docs/building.md)。

## 许可

本仓库的代码按 **GPL-2.0** 发布（见 `LICENSE`），U-Boot 和内核相关的部分本来就是 GPL。例外和第三方来源见 [NOTICE.md](NOTICE.md)：lwIP 是 BSD 许可；**镜像里的 TP-Link 和高通文件不属于本项目，也不受 GPL 约束**，版权归原公司所有。

本项目与 TP-Link、高通、OpenWrt 没有关系。

## 致谢

- [1980490718/u-boot-2016](https://github.com/1980490718/u-boot-2016)：恢复页的协议栈、DHCP 处理和界面风格
- [OpenWrt](https://openwrt.org/)、[lwIP](https://savannah.nongnu.org/projects/lwip/)、[luci-app-fleth](https://github.com/makeding/luci-app-fleth)
