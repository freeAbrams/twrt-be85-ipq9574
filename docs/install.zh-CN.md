# 安装、更新和恢复

[English](install.md) | 简体中文

适用：**Deco BE85 V2，原厂固件 1.3.0**，运行在第 1 个系统分区（slot 0）。镜像从本仓库的 Release 下载。

安装时 OpenWrt 只写第 2 个系统分区（`rootfs_1`），原厂固件和原厂 U-Boot 都不动。先装“试用”镜像：它只在下一次开机启动 OpenWrt，之后断电重启又回到原厂固件，满意了再改成长期使用。

| 文件 | 用途 |
|---|---|
| `be85-trial.ubi` | 第一次安装，用这个 |
| `be85-openwrt.itb` | 以后更新系统，不动 uboot2 |
| `be85-install.itb` | 更新系统和 uboot2 |
| `be85-slot.ubi` | 和试用镜像一样，但每次开机都启动 OpenWrt |
| `SHA256SUMS` | 校验值 |

## 1. 准备

1. **确认原厂恢复页能打开。** 这是 uboot2 万一卡死时不拆机的唯一退路。
   - 电脑用网线直连 Deco，地址设为 `192.168.0.100`，掩码 `255.255.255.0`。
   - 拔电，按住 **reset** 再上电，等灯闪过以后变成常亮的绿色再松手。
   - 打开 `http://192.168.0.1`，**只看，不要上传**，然后断电正常启动。
   - 打不开就不要继续。
2. 在 Deco App 里关掉自动更新。装好以后也**不要再用原厂系统在线更新**，它会写另一个分区，把 OpenWrt 擦掉。
3. 从 TP-Link 官网下载 BE85 V2 的原厂固件存好，恢复页要用。
4. 按 `tutorial/deco85-ssh-tutorial.tar.gz` 打开 SSH。

下面的命令在电脑上运行，把 `ROUTER_IP` 换成 Deco 的地址。

## 2. 检查和备份

```sh
IP=ROUTER_IP
ssh root@$IP 'cat /proc/cmdline; grep rootfs /proc/mtd; fw_printenv tp_boot_idx; fw_printenv ubi_expansion; df -h /tmp | tail -1'
```

全部符合才继续：
- 命令行里是 `ubi.mtd=rootfs `，**不是** `ubi.mtd=rootfs_1`。否则正在运行的就是第 2 个分区，下面的步骤会把它擦掉。
- `rootfs_1` 的大小是 `03000000`。它的编号（下面写作 `mtd16`）以你看到的为准。
- `tp_boot_idx` 没有定义，或者是 0。

备份会被改动的分区和设备自己的数据，里面有密码，请妥善保存：

```sh
umask 077; mkdir -p be85-backup
for n in $(ssh root@$IP "sed -n 's/^mtd\([0-9]*\):.*/\1/p' /proc/mtd"); do
  ssh root@$IP "dd if=/dev/mtd$n bs=131072 2>/dev/null" > be85-backup/mtd$n.bin
done
ssh root@$IP cat /proc/mtd > be85-backup/mtd.txt; ls -l be85-backup
```

## 3. 写入试用镜像

```sh
sha256sum -c SHA256SUMS
SIZE=$(stat -c %s be85-trial.ubi); md5sum be85-trial.ubi
ssh root@$IP 'cat > /tmp/be85-trial.ubi' < be85-trial.ubi
ssh root@$IP 'md5sum /tmp/be85-trial.ubi'
ssh root@$IP 'mtd erase rootfs_1 && mtd write /tmp/be85-trial.ubi rootfs_1; echo rc=$?'
ssh root@$IP "dd if=/dev/mtd16 bs=131072 count=$((SIZE / 131072)) 2>/dev/null | md5sum"
```

三个 md5 必须一样。不一样就从 `mtd erase` 重来，两次都不对就停下：只要没有执行下一步，设备仍然启动原厂固件。

不要用原厂自带的 `ubiformat -f`，它在模拟器里只写了第一块却报告成功。

## 4. 启动试用

OpenWrt 启动后是路由模式，自带 DHCP 服务器。**先拔掉接主路由器的网线**，否则家里会有两个 DHCP 服务器。电脑接到 2.5G 口。

```sh
ssh root@$IP 'fw_setenv tp_boot_idx 1; fw_printenv tp_boot_idx; sync; reboot'
```

- 等到绿灯常亮，最多 5 分钟。电脑会从这台设备拿到地址。
- 打开 http://192.168.1.1 或者 `ssh root@192.168.1.1`，用户 `root`，没有密码。**马上设一个密码。**
- WAN 是 10G 电口（`eth2`），自动获取地址。`eth0`、`eth1`（2.5G）和 `eth3`（SFP+/电口二合一）是 LAN。想换一个口当 WAN：在 网络 > 接口 里改 `wan` 和 `wan6` 的设备，再到 网络 > 接口 > 设备 里把那个口从 `br-lan` 移出去。
- 想当 AP 用，看下一节。
- Wi-Fi 默认是关的，在 网络 > 无线 里打开。区域（日本 / 美国）在 系统 > Deco BE85 里选，请遵守当地的规定。
- 还没决定长期使用时，重启前先运行 `fw_setenv boot_once system`，否则会回到原厂固件。

5 分钟后还找不到设备：拔电再插上，原厂固件会回来。

### 当 AP 用

所有网口放进同一个网桥，从主路由器拿地址：

```sh
ssh root@192.168.1.1
uci batch <<U
set network.lan.proto=dhcp
delete network.lan.ipaddr
delete network.lan.netmask
delete network.lan.ip6assign
delete network.wan
delete network.wan6
add_list network.@device[0].ports=eth2
set dhcp.lan.ignore=1
set dhcp.lan.dhcpv6=disabled
set dhcp.lan.ra=disabled
commit
U
reboot
```

试用期间重启前先运行 `fw_setenv boot_once system`。重启后再插上接主路由器的网线，它在主路由器里的名字是 `BE85`。

## 5. 决定

| 想要 | 怎么做 |
|---|---|
| 长期使用 OpenWrt | 在 OpenWrt 里运行 `fw_setenv boot_target`（后面什么都不写），然后重启 |
| 先回原厂 | 拔电再插上 |
| 以后只启动一次原厂 | 恢复页 > 设备 > 只启动一次原厂固件 |
| 彻底不用了 | 在**原厂系统**里运行 `fw_setenv tp_boot_idx`（后面什么都不写） |

## 6. 更新

原厂固件还在第 1 个分区时，LuCI 里的更新会因为空间不够而拒绝，请用恢复页：

1. 拔电，按住 **WPS** 再上电，等灯变蓝后松手。
2. 电脑用网线连到 Deco 的电口（光口在这里不通），会自动得到地址。没有的话手动设为 `192.168.0.100`，掩码 `255.255.255.0`。
3. 打开 `http://192.168.0.1`，选择 `be85-openwrt.itb`，检查通过后点“写入闪存”。设置会保留，自己装的软件要重新装。还想保留别的文件，更新前在 LuCI 的“系统 > 备份与升级 > 配置”里加上路径。
4. 灯变绿，6 秒后自动重启。开始写入以后可以关掉网页。

不想按 WPS 的话，在 OpenWrt 里运行 `fw_setenv boot_once recovery; reboot` 也能进恢复页。

20261227 和更早的版本是旧恢复页：**上电前就要插好网线**，地址要手动设，写完要手动断电重启。从旧版升级请上传 `be85-install.itb`，这样才会装上新的恢复页。

灯的含义：

| 灯 | 含义 |
|---|---|
| 蓝 | 恢复页，等待上传 |
| 蓝，闪烁 | 恢复页，没有网线（可以现在插） |
| 黄 | 正在写入，不要断电 |
| 绿 | 写入成功 |
| 红 | 失败，页面仍然可以用，重新上传 |

恢复页没有密码，和它在同一个网段的人都能打开。它发现网络里有别的 DHCP 服务器时，自己不会分配地址。

不用浏览器也可以：

```sh
curl -H 'X-BE85: 1' --data-binary @be85-openwrt.itb http://192.168.0.1/api/upload
curl -H 'X-BE85: 1' -X POST http://192.168.0.1/api/flash
```

## 7. 出问题时

| 情况 | 怎么办 |
|---|---|
| OpenWrt 起不来 | 连续 3 次启动没有成功，uboot2 会自动改为启动原厂固件；也可以按住 WPS 上电，重新上传 |
| 恢复页也打不开 | 原厂恢复页：按住 reset 上电，上传原厂固件。它恢复第 1 个分区，并从那里启动 |
| 原厂恢复页也打不开 | 需要拆机，用串口或闪存编程器 |

不要设置 `ubi_expansion`，不要擦除 `0:APPSBLENV`：原厂固件没有它就不能自动启动。
