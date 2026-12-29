# Installation, updates and recovery

English | [简体中文](install.zh-CN.md)

For the **Deco BE85 V2 with stock firmware 1.3.0** running from the first firmware slot (slot 0). Download the images from the releases of this repository.

The installation writes only the second slot (`rootfs_1`). The stock firmware and the stock U-Boot stay as they are. Install the *trial* image first: it starts OpenWrt at the next start only, every later power-on brings back the stock firmware, until you decide to keep OpenWrt.

| File | Use |
|---|---|
| `be85-trial.ubi` | first installation |
| `be85-openwrt.itb` | later updates of the system, leaves uboot2 alone |
| `be85-install.itb` | update of the system and uboot2 |
| `be85-slot.ubi` | like the trial image, but starts OpenWrt every time |
| `SHA256SUMS` | checksums |

## 1. Preparation

1. **Make sure that the stock recovery page opens.** It is the only way back without opening the case if uboot2 ever hangs.
   - Connect a PC directly to the Deco, address `192.168.0.100`, mask `255.255.255.0`.
   - Unplug the Deco, hold **reset**, plug it in, and release the button when the light has stopped changing and stays green.
   - Open `http://192.168.0.1`. **Only look, upload nothing.** Then unplug and start normally.
   - If it does not open, do not go on.
2. Turn off automatic updates in the Deco app. **Never run an online update of the stock firmware afterwards** either: it writes the other slot and erases OpenWrt.
3. Download the stock firmware of the BE85 V2 from TP-Link and keep it. The stock recovery page needs it.
4. Open SSH with `tutorial/deco85-ssh-tutorial.tar.gz`.

Run the commands below on a PC. Replace `ROUTER_IP` with the address of the Deco.

## 2. Check and back up

```sh
IP=ROUTER_IP
ssh root@$IP 'cat /proc/cmdline; grep rootfs /proc/mtd; fw_printenv tp_boot_idx; fw_printenv ubi_expansion; df -h /tmp | tail -1'
```

Go on only if all of this is true:
- The command line contains `ubi.mtd=rootfs ` and **not** `ubi.mtd=rootfs_1`. Otherwise the running system is in the second slot and would be erased.
- `rootfs_1` has the size `03000000`. Its number is written as `mtd16` below; use the one you see.
- `tp_boot_idx` is not defined, or 0.

Back up all partitions. The files contain passwords and the data of your unit, keep them safe:

```sh
umask 077; mkdir -p be85-backup
for n in $(ssh root@$IP "sed -n 's/^mtd\([0-9]*\):.*/\1/p' /proc/mtd"); do
  ssh root@$IP "dd if=/dev/mtd$n bs=131072 2>/dev/null" > be85-backup/mtd$n.bin
done
ssh root@$IP cat /proc/mtd > be85-backup/mtd.txt; ls -l be85-backup
```

## 3. Write the trial image

```sh
sha256sum -c SHA256SUMS
SIZE=$(stat -c %s be85-trial.ubi); md5sum be85-trial.ubi
ssh root@$IP 'cat > /tmp/be85-trial.ubi' < be85-trial.ubi
ssh root@$IP 'md5sum /tmp/be85-trial.ubi'
ssh root@$IP 'mtd erase rootfs_1 && mtd write /tmp/be85-trial.ubi rootfs_1; echo rc=$?'
ssh root@$IP "dd if=/dev/mtd16 bs=131072 count=$((SIZE / 131072)) 2>/dev/null | md5sum"
```

All three md5 sums must be the same. If not, repeat from `mtd erase`; stop if it fails twice. As long as you have not done the next step, the unit still starts the stock firmware.

Do not use the `ubiformat -f` of the stock firmware: in the emulator it wrote only the first block and still reported success.

## 4. Start the trial

OpenWrt starts as a router with its own DHCP server. **Unplug the cable to your main router first**, otherwise two DHCP servers run in your network. Connect a PC to a 2.5G port.

```sh
ssh root@$IP 'fw_setenv tp_boot_idx 1; fw_printenv tp_boot_idx; sync; reboot'
```

- Wait until the light is steady green, five minutes at most. The PC gets an address from the unit.
- Open LuCI at http://192.168.1.1 or use `ssh root@192.168.1.1`, user `root`, no password. **Set a password at once.**
- WAN is the 10G RJ45 port (`eth2`), it asks for an address by DHCP. `eth0` and `eth1` (2.5G) and `eth3` (SFP+/RJ45 combo) are LAN. To use another port as WAN, change the device of `wan` and `wan6` in Network > Interfaces and take that port out of `br-lan` in Network > Interfaces > Devices.
- To use the unit as an access point, see the next section.
- Wi-Fi is off at first; turn it on in Network > Wireless. The region (Japan or US) is in System > Deco BE85. Follow the rules of your country.
- Before a restart during the trial, run `fw_setenv boot_once system`; otherwise the stock firmware starts.

If the unit cannot be found after five minutes, unplug it and plug it in again: the stock firmware comes back.

### As an access point

All ports in one bridge, address from your main router:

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

During the trial run `fw_setenv boot_once system` before the reboot. Then connect the cable to your main router. The unit shows up there as `BE85`.

## 5. Decide

| Wish | How |
|---|---|
| Keep OpenWrt | in OpenWrt: `fw_setenv boot_target` (nothing after it), then restart |
| Back to stock for now | unplug and plug in |
| Start stock once later on | recovery page > Device > Start stock firmware once |
| Give up completely | in the **stock** system: `fw_setenv tp_boot_idx` (nothing after it) |

## 6. Updates

While the stock firmware is in the first slot, the update in LuCI refuses for lack of space. Use the recovery page:

1. Unplug the unit, hold **WPS**, plug it in, release the button when the light is blue.
2. Connect a PC with a cable to one of the RJ45 ports. The SFP+ port does not work here. The PC gets an address by itself; if not, set `192.168.0.100`, mask `255.255.255.0`.
3. Open `http://192.168.0.1`, choose `be85-openwrt.itb`, and press "Write to flash" after the check. Your settings are kept. Packages you installed have to be installed again. To keep other files, add them in LuCI under System > Backup / Flash Firmware > Configuration before the update.
4. The light turns green and the unit restarts after 6 seconds. You can close the page once writing has started.

Instead of holding WPS you can run `fw_setenv boot_once recovery; reboot` in OpenWrt.

The images 20261227 and older have the first recovery page: **the cable must be connected before power-on**, the address must be set by hand, and you restart the unit yourself with a power cycle. When you come from such a version, upload `be85-install.itb`, it brings the new recovery page.

| Light | Meaning |
|---|---|
| blue | recovery page, ready |
| blue, blinking | recovery page, no cable (you can connect it now) |
| yellow | writing, do not disconnect the power |
| green | written |
| red | failed; the page still works, upload again |

The recovery page has no password: everybody on the same network segment can open it. It gives out no addresses when there is another DHCP server on the network.

Without a browser:

```sh
curl -H 'X-BE85: 1' --data-binary @be85-openwrt.itb http://192.168.0.1/api/upload
curl -H 'X-BE85: 1' -X POST http://192.168.0.1/api/flash
```

## 7. If something goes wrong

| Situation | What to do |
|---|---|
| OpenWrt does not start | after three failed starts in a row uboot2 starts the stock firmware by itself; or hold WPS at power-on and upload again |
| The recovery page does not open either | stock recovery page: hold reset at power-on and upload the stock firmware. It restores the first slot and starts from there |
| The stock recovery page does not open either | open the case, use the serial console or a flash programmer |

Never set `ubi_expansion` and never erase `0:APPSBLENV`: the stock firmware does not start by itself without it.
