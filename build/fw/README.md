# BE85 firmware: OpenWrt 23.05.5 userspace, stock kernel and driver

`./build.sh` writes to `out/`:
- `be85-openwrt.itb`: normal update package, for LuCI, `sysupgrade` and the recovery page. Leaves the boot loader alone.
- `be85-install.itb`: the same with uboot2, for the first installation or to change uboot2.
- `be85-slot.ubi`, `be85-trial.ubi`: whole system slot; the trial image starts once and then hands back to the stock firmware
  (first installation without serial input, see `../boot2/README.md`).
- `root.sqfs`: the root file system alone.

The root file system must stay at or below 147 blocks (17.8 MiB), otherwise updates are no longer power-cut safe.

- `files/` overlay on top of the packages. Main parts:
  - `etc/board.d/02_network` and `etc/uci-defaults/90_be85` defaults of an empty configuration: router, LAN 192.168.1.1/24 with DHCP on
    `eth0` `eth1` `eth3` (2 x 2.5G, 10G combo port), WAN by DHCP on `eth2` (10G RJ45), radios off. Settings kept in an update stay as they are.
  - `etc/uci-defaults/91_be85_bridge` sets `macaddr` of `br-lan` to the address of the unit, also in kept settings that have none. netifd
    otherwise takes the address of the first port by name each time it makes the bridge, and `ath0` comes before `eth0`.
    A changed `network.lan` still makes the bridge anew, and `wifi reload` loads such a change too: load it with `/etc/init.d/network reload`.
  - `lib/netifd/wireless/mac80211.sh` drives the QCA Wi-Fi driver from the normal `/etc/config/wireless`, so LuCI works
    as on any OpenWrt device. Extra options: `beamforming` (radio), `mlo_group` (interface).
  - `etc/init.d/qca-wifi` loads the driver in the background; it stays off on the third unconfirmed start in a row.
  - `etc/init.d/be85-confirm` tells the boot loader that a start was good. A new version is confirmed only after an answer
    from the network (DHCP address or a confirmed neighbour); `/etc/be85-confirmed` then allows later starts without one.
    The Wi-Fi driver stays off on the third unconfirmed start, so the first starts of a new version need a cable.
  - `etc/config/be85` `region` JP or US: board data (power tables), regulatory database and country, used at boot.
  - `etc/init.d/be85-radio24`, `usr/libexec/be85/radio24` mend the 2.4 GHz radio. About one start in five leaves it in a state in which nobody understands what it sends in
    OFDM: clients fall back to 802.11b rates and are thrown out again and again. After every start (boot, `wifi`, LuCI) and every 5 minutes the service reads the radio's frame
    counters every 10 s until 500 OFDM frames are sent, 60 s at most, and resets the chip (`cfg80211tool wifi0 pdev_reset 5`, nobody is thrown out) until it is good. After five
    resets it rests for half an hour; never more than ten in an hour. With no clients the state cannot be seen, it waits for them.
    `/var/run/qca-wlan/radio24`: `state` unknown, good, bad or gave-up, `resets`, `since`, `seen`, and for gave-up a `reason`: `resting` (tries again), `devices-silent`,
    `stopped-until-boot:driver-does-not-answer` or `stopped-until-boot:reset-hangs`. Resets so far: `/var/run/qca-wlan/radio24.times`.
    Off with one line: `uci set be85.radio.mend24=0; uci commit be85; /etc/init.d/be85-radio24 restart`; on again with `uci delete be85.radio.mend24` in its place.
    Stopped by `driver-does-not-answer`: read the counters by hand (`cat /sys/kernel/debug/qdf/dp_wifistats_wifi0/cmd37`); if they come, `rm /var/run/qca-wlan/radio24.hung` and
    the service goes on within 30 s. By `reset-hangs`: `reboot`.
    With little traffic the counters can miss a bad radio. For this the option `mend24_hosts` in `/etc/config/be85`, section `radio`, names devices on 2.4 GHz that are always
    there (default none): `uci set be85.radio.mend24_hosts='192.0.2.1 192.0.2.2'; uci commit be85; /etc/init.d/be85-radio24 restart`. When none answers a ping for 5 minutes and
    the radio was not known to be good since its last start or reset, it is reset, three times in 6 hours at most. Only devices in the unit's own network, not behind a router:
    when that restarts, they would seem silent.
  - `usr/sbin/fan` fan level and speed: `fan`, `fan auto`, `fan 0` to `fan 3`, `fan limits` (temperatures of the automatic mode, `etc/fan_config.json`);
    in LuCI under System > Fan. A fixed level (`be85.fan.level`)
    replaces `main_fanctrl` in the service `be85-board`; `etc/init.d/be85-fan` does this at boot.
  - `lib/upgrade/platform.sh` atomic update from Linux. TP-Link images are refused: going back to stock is only possible
    from the boot loader. `sysupgrade -F` does not skip the check of the package. `lib/preinit/79_be85_update` finishes an
    update that lost power after the new system was in place but before its overlay was. After an update from the recovery page, which leaves
    the overlay alone, it starts a new overlay and takes over what `sysupgrade` would save (`/etc/sysupgrade.conf`, `lib/upgrade/keep.d`,
    configuration files of packages). `/etc/be85-system` names the system an overlay belongs to.
- MAP-E / DS-Lite: `fleth` (github.com/makeding/luci-app-fleth, pinned in `pkg/prepare.sh`) with `pkg/fleth.patch`. The tunnel is made by
  netifd and has no FMR rules, a tunnel with FMR would not be offloaded by the PPE. The interface must be in a firewall zone (`wan`).
  Left out: `ipip6hp` (needs nftables) and `ipip6h`. It is a package of its own (`feed/luci-proto-fleth_*_all.ipk`), so a running unit
  can get a new version with `opkg install` and `/etc/init.d/network restart`.
- `pkg/` package list, local feed (`mkfeed.py`), vendor file list (`stock.py`), C parts (`build-c.sh`), LuCI patch,
  Chinese strings (`po.zh`), downloads (`prepare.sh`), `data/` (made by `mkdata.sh`).
  `ubox-logd.patch`: the `logd` of 23.05 crashes and loses all messages when several programs read the log at once; ours replaces it in the image, `logread` is the original (test: `t_logd.py`).
- `trace/` checks the Wi-Fi handler without hardware. `oracle.sh <config>` replays the stock scripts with stub tools and
  shows what they would do, `new.sh <config>` runs our handler under the real netifd, `matrix.py` compares both.
  Known harmless differences: `ht_capab` on 6 GHz, and EHT160 on channel 136 (we use 80 MHz there).
- `test/` runs the image. In the BE85 emulator (`build/emu`, stock kernel, no radios): `t_boot.py`, `t_upgrade.py`,
  `t_upcut.py` (power cuts at the end of an update), `t_overlay.py` (what they leave behind), `t_kept.py` (recovery page, over older versions), `t_confirm.py`, `t_install.py serial|stock`.
  Without an emulator, in small containers: `t_radio24.py` (service for 2.4 GHz).
  In a generic virtual machine with simulated radios and the real QCA hostapd: `t_wifi.py` (clients join), and with
  `t_wifi.py --keep` running, `luci.sh` (browser: BE mode, MLO, beamforming, region). `t_bridge.py` uses both: address of `br-lan`.

Driver notes: transmit power is given in dBm (not mBm), only `fixed` works, 0 means default. It is an upper limit; the
board data of the region always applies.

Traps found while testing:
- The serial driver of this kernel drops all input unless the command line has `test_mode=enable` (uboot2 passes it).
- Modules on top of the PPE hang in `init` when the PPE did not start; `/etc/init.d/be85-board` loads them after a check.
- Never leave an overlay under another root file system. Its files hide the new ones, and overlayfs notes the inode number of a file it copies up:
  in the next image that is another file, and the copy gives "Stale file handle" or the wrong content. Newer kernels ignore the notes, here
  `CONFIG_OVERLAY_FS_XINO_AUTO=y` keeps that fix (a888db310195) from working.
- `qca-hapd-supp` works only when `argv[0]` is exactly `hostapd` or `wpa_supplicant`, i.e. started through PATH.

Not testable without the hardware: Ethernet and PPE, loading the Wi-Fi driver, real MLO, transmit power, scans, throughput.
