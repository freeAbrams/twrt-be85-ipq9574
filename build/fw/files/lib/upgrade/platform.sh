# TP-Link Deco BE85 V2 with the second stage boot loader (uboot2).
#
# An update package (.itb, made by build/boot2/pack.py) holds the kernel, the root file system and optionally uboot2.  All
# parts are written to new UBI volumes of the system slot, read back, and then take over their names in one atomic change
# of the volume table.  A power cut leaves either the old or the new system.  Stock TP-Link firmware is refused: going
# back to it is only possible from the boot loader.

RAMFS_COPY_BIN='head tr sync hexdump md5sum be85-fit ubimkvol ubirmvol ubiupdatevol ubirename sha256sum fw_printenv fw_setenv'
RAMFS_COPY_DATA='/usr/libexec/be85/volumes /etc/fw_env.config'
REQUIRE_IMAGE_METADATA=0

be85_need() {	# LEBs for one image
	local n; n="$(be85-fit size "$1" "$2")" && echo $(((n + 126975) / 126976)) || echo 0
}

platform_check_image() {
	local u free need n v

	be85-fit check "$1" || return 1
	u="$(/usr/libexec/be85/volumes dev ubi_rootfs)" && u="${u%_*}" || { echo "The system slot was not found."; return 1; }
	need=$(($(be85_need "$1" linux) + $(be85_need "$1" rootfs) + $(be85_need "$1" uboot2)))
	free="$(cat "/sys/class/ubi/$u/avail_eraseblocks")"
	for n in linux_new ubi_rootfs_new kernel_new linux_old ubi_rootfs_old kernel_old rootfs_data_old; do
		v="$(/usr/libexec/be85/volumes dev $n)" && free=$((free + $(cat "/sys/class/ubi/$v/reserved_ebs")))
	done
	[ "$need" -le "$free" ] || {
		echo "The package needs $need blocks beside the running system, only $free are free."
		echo "Install it from the recovery page of the boot loader (hold WPS at power-on, http://192.168.0.1)."
		return 1
	}
}

be85_write() {	# package, image, volume, type
	local size v u="$BE85_UBI"

	size="$(be85-fit size "$1" "$2")" || return 0
	v="$(/usr/libexec/be85/volumes dev "$3_new")" && ubirmvol "/dev/$u" -N "$3_new"
	ubimkvol "/dev/$u" -N "$3_new" -s "$size" -t "$4" || return 1
	v="$(/usr/libexec/be85/volumes dev "$3_new")" || return 1
	[ -c "/dev/$v" ] || mknod "/dev/$v" c $(tr : ' ' < "/sys/class/ubi/$v/dev")
	be85-fit extract "$1" "$2" | ubiupdatevol "/dev/$v" -s "$size" - || return 1
	sync
	[ "$(be85-fit extract "$1" "$2" | sha256sum)" = "$(head -c "$size" "/dev/$v" | sha256sum)" ] || { echo "$3: read back differs"; return 1; }
	BE85_RENAME="$BE85_RENAME $3 $3_old $3_new $3"
}

platform_do_upgrade() {
	local n v ov

	# "sysupgrade -F" comes here even if platform_check_image refused the file
	be85-fit check "$1" || {
		echo "The package is damaged or not for this device, the running system stays in place."
		sleep 3; umount -a; reboot -f
	}
	BE85_UBI="$(/usr/libexec/be85/volumes dev ubi_rootfs)"; BE85_UBI="${BE85_UBI%_*}"
	BE85_RENAME=
	for n in linux_new ubi_rootfs_new kernel_new linux_old ubi_rootfs_old kernel_old rootfs_data_old; do
		v="$(/usr/libexec/be85/volumes dev $n)" && ubirmvol "/dev/$BE85_UBI" -N $n
	done
	be85_write "$1" linux linux static && be85_write "$1" rootfs ubi_rootfs dynamic && be85_write "$1" uboot2 kernel static || {
		echo "Writing failed, the running system stays in place."
		sleep 3; umount -a; reboot -f
	}

	# The overlay starts empty and takes the saved configuration, like on every other OpenWrt device.  upper.id is written
	# when upper.new is complete and names the root file system it belongs to: lib/preinit/79_be85_update uses it to finish
	# or to drop this step after a power cut.
	ov="$(/usr/libexec/be85/volumes dev rootfs_data)"
	mkdir -p /tmp/ov
	if [ -n "$ov" ] && mount -t ubifs "/dev/$ov" /tmp/ov && mount -o remount,rw /tmp/ov; then
		rm -f /tmp/ov/upper.id; rm -rf /tmp/ov/upper.new /tmp/ov/upper.old; mkdir -p /tmp/ov/upper.new
		[ -n "$UPGRADE_BACKUP" ] && [ -f "$UPGRADE_BACKUP" ] && cp "$UPGRADE_BACKUP" /tmp/ov/upper.new/sysupgrade.tgz
		sync
		be85-fit extract "$1" rootfs | /usr/libexec/be85/volumes id - > /tmp/ov/upper.id
		sync
	else
		echo "The overlay cannot be mounted. The new system gets it unchanged."
	fi
	ubirename "/dev/$BE85_UBI" $BE85_RENAME || {
		echo "Changing the volume names failed, the running system stays in place."
		rm -f /tmp/ov/upper.id; rm -rf /tmp/ov/upper.new; umount /tmp/ov; sleep 3; reboot -f
	}
	[ -d /tmp/ov/upper.new ] && {
		mv /tmp/ov/upper /tmp/ov/upper.old; mv /tmp/ov/upper.new /tmp/ov/upper; sync
		rm -f /tmp/ov/upper.id; rm -rf /tmp/ov/upper.old /tmp/ov/work; sync; umount /tmp/ov
	}
	fw_setenv bootcount 2> /dev/null
	echo "Update complete."
}

platform_copy_config() { :; }		# done above
