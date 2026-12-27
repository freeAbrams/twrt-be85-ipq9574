# BE85 second stage (uboot2)

Status 2026-12-27: the version without the new recovery page runs on the real unit (firmware 20261227). The new page was tested in the
emulator only (`build/emu`).

## Boot chain
stock U-Boot (never modified) -> UBI volume `kernel` of the slot chosen by `tp_boot_idx` = uboot2 -> own system or stock firmware.

- Linked at 0x4c400000. The stock U-Boot does not relocate and occupies 0x4a100000-0x4a5fffff.
- Never writes outside the two 48 MiB slots; the stock U-Boot environment is never written.
- Layout is detected from flash content: *dual* (other slot = stock firmware, overlay in the system slot) or
  *merged* (other slot = one UBI volume `rootfs_data`, about 37 MB usable).
- Linux partition names: `system`, `stock` or `overlay`; every other partition is read-only except `runtime_data`.
  That includes `0:APPSBLENV`: `tp_boot_idx` cannot be changed from the running system, only from the boot loader.

## Commands (prompt: type `tpl` within 1 s, serial 115200)
`be85 status | boot system | boot stock | flash <addr> <size> | set <name> [value] | wipe | merge erase-stock-firmware | recovery`

Settings (also `fw_printenv`/`fw_setenv` from Linux on volumes `ubootenv`, `ubootenv2`, size 0x4000):
`boot_target` (stock/system/recovery), `boot_once`, `bootlimit` (default 3, 0 = off), `bootargs_extra`.
**Linux must run `fw_setenv bootcount` (delete it) after a good start**, otherwise the fourth start uses the fallback.

Hold WPS at power-on: recovery page on http://192.168.0.1, see below. Hold reset: the untouched stock recovery page.
Our page gives up ten minutes after the last request and restarts the unit, so a unit whose system did not start three
times (merged layout) tries again by itself. U-Boot ignores Ctrl-C during an automatic start; for the prompt type `tpl` at
power-on. `be85 recovery` typed at the prompt waits forever.

## Recovery page (`../uboot/web/`)
lwIP, the DHCP message handling and the look come from github.com/1980490718/u-boot-2016 (commit 72f6c82, GPL-2.0); the HTTP server
`be85_web.c` and the page `html/index.html` are ours. Requests are listed at the top of `be85_web.c`; with curl:
`curl -H 'X-BE85: 1' --data-binary @be85-openwrt.itb http://192.168.0.1/api/upload`, then `curl -H 'X-BE85: 1' -X POST http://192.168.0.1/api/flash`.
- Light: blue = ready, blinking blue = no cable (it can be connected later), yellow = writing, green = done (restarts after 6 s), red = failed,
  the page stays usable.
- The computer gets an address by DHCP. Before that the unit looks for another DHCP server for 5.5 s and stays silent when there is one,
  because the unit may still be connected to the home network. dnsmasq needs 3 s for its answer.
- Upload and check do not touch the flash; "write" is a second request. Info, settings, factory reset, console and backup of every partition
  (also raw with spare area, identical to a programmer dump). Pages for U-Boot, ART, CDT, partition table and whole-flash writing were left
  out on purpose, and the write guard would refuse them.
- Flash work runs only in the main loop. The guard functions around flash reads, writes and erases call `be85_web_yield()`, which keeps the
  connections alive; nothing that runs in a network callback may read or write the flash.
- No password: whoever is on the same network segment can use the page while it is open. Backups contain Wi-Fi passwords.

## Files
- `pack.py`: uboot2 FIT, linux FIT, update package (`... wipe` = user accepts losing the overlay), whole slot image.
- `../uboot/build-boot2.sh`, patch `../uboot/patches/0003-be85-boot2.patch` on top of `src-stock`.
- `t_web.py`, `t_browser.py`: the recovery page over an emulated network card with the unmodified driver (`../emu/net.py`: container with
  tap0, browser, DHCP client and server).
- `run-all.sh`: full emulator regression; `t_ram.py`: first installation from RAM over serial.

## First installation that keeps the unit bootable (tested in the emulator, `build/fw/test/t_install.py`)
**Before anything else make sure that the stock firmware runs from slot 0**, because slot 1 is erased and uboot2 assumes slot 1
when it is started from RAM: `/proc/cmdline` of the stock system must contain `ubi.mtd=rootfs`, not `ubi.mtd=rootfs_1`
(in the stock U-Boot: `printenv tp_boot_idx` is undefined or 0). If it runs from slot 1, stop: these steps would erase it.

With serial input:
1. `tpl` in the stock U-Boot, load `uboot2.itb` to 0x60000000 and `be85-install.itb` to 0x62000000 (tftp).
2. `bootm 0x60000000#config@BE85_2_0_0`, then in uboot2 `be85 flash 62000000 <size>`: only slot 1 is written.
3. `be85 boot system` to try it. A power cycle still starts the stock firmware until `tp_boot_idx` is set to 1.

Without serial input, as root on the stock system, with `be85-trial.ubi` (made by `pack.py trial`) in `/tmp`. `mtd16` below is
the number of `rootfs_1` on this unit, check it in `/proc/mtd`:
1. `mtd erase rootfs_1`, `mtd write /tmp/be85-trial.ubi rootfs_1`, then compare
   `dd if=/dev/mtd16 bs=131072 count=<size / 131072> | md5sum` with the file. Do not use the stock `ubiformat -f`: it wrote only
   the first block of this image and still returned 0.
2. `fw_setenv tp_boot_idx 1`, `reboot`. This one start is OpenWrt, every later power-on starts the stock firmware.
3. `fw_setenv boot_target` in OpenWrt keeps OpenWrt.
If uboot2 itself hangs there is no automatic way back: use the stock recovery page (hold reset), remove `tp_boot_idx` in the stock
U-Boot over serial, or a programmer. Check that the page opens beforehand.
Do not run an online update of the stock firmware while OpenWrt is in slot 1: it writes the slot that is not running, which
erases OpenWrt together with uboot2.

## Rules
- Normal update packages do not contain uboot2: there is one copy of it, and every update would rewrite it. Use
  `be85-install.itb` for the first installation, when slot 1 is unreadable, or to change uboot2 on purpose.
- Root volume must be named `ubi_rootfs`, squashfs must be xz.
- Never pass `ubi_expansion=true` to the kernel (uboot2 refuses it).
- Do not erase the U-Boot environment: the stock firmware alone does not start without it (uboot2 does).
