#!/bin/sh
# "wifi config": default /etc/config/wireless for the three radios of the QCA driver
append DRIVERS "mac80211"

detect_mac80211() {
	local d band ch mode enc phy n region

	region="$(cat /tmp/sysinfo/be85_region 2> /dev/null)"
	for n in 0 1 2; do
		d="wifi$n"
		[ -d "/sys/class/net/$d/phy80211" ] || continue
		phy="$(cat "/sys/class/net/$d/phy80211/name")"
		enc=none
		case "$(cat "/sys/class/net/$d/supported_bands")" in
			2GHz*) band=2g ch=auto mode=EHT20;;
			5GHz*) band=5g ch=36 mode=EHT80;;
			6GHz*) band=6g ch=37 mode=EHT160 enc=owe;;
			*) continue;;
		esac
		uci -q get "wireless.radio$n" > /dev/null && {
			[ "$(uci -q get "wireless.radio$n.phy")" = "$phy" ] || uci set "wireless.radio$n.phy=$phy"
			continue
		}
		uci -q batch <<-U
			set wireless.radio$n=wifi-device
			set wireless.radio$n.type='mac80211'
			set wireless.radio$n.phy='$phy'
			set wireless.radio$n.band='$band'
			set wireless.radio$n.channel='$ch'
			set wireless.radio$n.htmode='$mode'
			set wireless.radio$n.country='${region:-JP}'
			set wireless.radio$n.beamforming='1'
			set wireless.radio$n.disabled='1'
			set wireless.default_radio$n=wifi-iface
			set wireless.default_radio$n.device='radio$n'
			set wireless.default_radio$n.network='lan'
			set wireless.default_radio$n.mode='ap'
			set wireless.default_radio$n.ssid='OpenWrt'
			set wireless.default_radio$n.encryption='$enc'
		U
		[ "$band" = 2g ] && uci set "wireless.radio$n.legacy_rates=1"
	done
	uci -q changes wireless | grep -q . && uci commit wireless
}
