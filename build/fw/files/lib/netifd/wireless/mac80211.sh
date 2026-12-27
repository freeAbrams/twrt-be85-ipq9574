#!/bin/sh
# netifd wireless handler for the QCA driver (qca-wifi 12.5, QCN9224) of the TP-Link Deco BE85.
#
# It answers to the uci type "mac80211", so LuCI and all OpenWrt tools treat the radios like any other nl80211
# hardware.  BSS options (encryption, 802.11r/k/v/w, RADIUS ...) come from the standard /lib/netifd/hostapd.sh.
# The order of the driver calls is the one of the stock firmware, see build/fw/trace (oracle.sh) in the project.
#
# /etc/config/wireless, additions to the usual options:
#   wifi-device  radio_dev   wifi0 | wifi1 | wifi2       (default: found through phy or band)
#   wifi-device  beamforming 1 (default) | 0             all transmit beamforming modes together, like the TP-Link switch
#   wifi-iface   mlo_group   name; interfaces with the same name on different radios form one Wi-Fi 7 MLD.
#                            SSID, encryption and key must be the same on all of them.
#
# The region (board data with the power tables, regulatory database, country) is loaded with the driver at boot, see
# /etc/init.d/qca-wifi and "option region" in /etc/config/be85.

. /lib/netifd/netifd-wireless.sh
. /lib/netifd/hostapd.sh
. /lib/functions/system.sh

init_wireless_driver "$@"

RUN=/var/run/qca-wlan
HOSTAPD_GLOBAL=/var/run/hostapd/global
SUPPLICANT_GLOBAL=/var/run/wpa_supplicantglobal
N="
"

drv_mac80211_init_device_config() {
	hostapd_common_add_device_config

	config_add_string path phy radio_dev 'macaddr:macaddr' band hwmode tx_burst
	config_add_string channel htmode
	config_add_array channels scan_list
	config_add_int beacon_int chanbw frag rts distance txpower min_tx_power antenna_gain
	config_add_int rxantenna txantenna txchainmask rxchainmask
	config_add_boolean noscan ht_coex acs_exclude_dfs background_radar diversity
	config_add_boolean beamforming su_beamformer su_beamformee mu_beamformer mu_beamformee
	config_add_boolean he_su_beamformer he_su_beamformee he_mu_beamformer
	config_add_boolean ldpc short_gi_20 short_gi_40 short_gi_80 short_gi_160 tx_stbc rx_stbc
	config_add_boolean vht_txop_ps vht160 rxldpc htc_vht tx_antenna_pattern rx_antenna_pattern
}

drv_mac80211_init_iface_config() {
	hostapd_common_add_bss_config

	config_add_string 'macaddr:macaddr' ifname mlo_group
	config_add_boolean wds powersave enable start_disabled
	config_add_string wds_bridge mode
	config_add_int maxassoc max_listen_int dtim_period
	config_add_array scan_list
}

log() { logger -t qca-wlan "$radio_dev: $*"; }

# driver parameter; an unknown one is logged and does not stop the setup
qset() {
	local out
	out="$(cfg80211tool "$@" 2>&1)" || log "cfg80211tool $* failed: $out"
	case "$out" in *Unsupported*|*unrecognized*) log "cfg80211tool $*: not supported";; esac
}

wpa_global() { wpa_cli -g "$1" raw "$2" 2>/dev/null | tail -n1; }

# One radio at a time.  The lock belongs to the open file and ends with this script, also when netifd kills it: "network restart"
# does that while the radios still go down.  OpenWrt's "lock" would leave a process that holds it for ever, and no radio starts.
wlan_lock() { exec 9> /var/lock/qca-wlan; flock 9; }
wlan_unlock() { exec 9>&-; }

# radio_dev (wifiN) and phy (phyM) of this section
find_radio() {
	local d want

	json_get_vars radio_dev phy band hwmode
	[ -z "$band" ] && case "$hwmode" in
		11a) band=5g;;
		*) band=2g;;
	esac
	case "$band" in 2g) want=2GHz link_id=0;; 5g) want=5GHz link_id=1;; 6g) want=6GHz link_id=2;; *) return 1;; esac
	# the names depend on the order in which the radios came up, so the band decides
	for d in "$radio_dev" $(ls /sys/class/net); do
		case "$d" in wifi*) ;; *) continue;; esac
		grep -q "$want" "/sys/class/net/$d/supported_bands" 2>/dev/null || continue
		radio_dev="$d"
		phy="$(cat "/sys/class/net/$d/phy80211/name")"
		idx="${d#wifi}"
		return 0
	done
	radio_dev=
	return 1
}

# channel, htmode -> driver mode, hostapd operation parameters
channel_setup() {
	local width gen
	local ch="$channel" up seg base span

	case "$ch" in ""|auto|acs_survey) ch=0;; esac
	channel="$ch"
	gen="${htmode%%[0-9]*}"; width="${htmode#$gen}"
	case "$gen" in EHT|HE|VHT|HT|NOHT) ;; *) gen=HT;; esac
	width="${width%%[+-]*}"; width="${width:-20}"
	[ "$band" = 6g ] && case "$gen" in EHT|HE) ;; *) gen=HE;; esac
	case "$gen:$band" in EHT:6g) ;; *:2g) [ "$width" -gt 40 ] && width=40;; *) [ "$width" -gt 160 ] && width=160;; esac
	[ "$gen" = HT ] && [ "$width" -gt 40 ] && width=40
	[ "$gen" = NOHT ] && width=20

	oper=
	sec=
	case "$band" in
		2g)
			hw=g
			case "$htmode" in
				*+) sec=+;;
				*-) sec=-;;
				*) if [ "$ch" -ge 6 ]; then sec=-; else sec=+; fi;;
			esac
			case "$gen" in
				EHT) drvmode="11GEHT$width"; std="n ac ax be";;
				HE) drvmode="11GHE$width"; std="n ac ax";;
				VHT|HT) drvmode="11NGHT$width"; std="n";;
				NOHT) drvmode="11G"; std=;;
			esac
			case "$width:$htmode" in 40:*+) drvmode="${drvmode}PLUS";; 40:*-) drvmode="${drvmode}MINUS";; esac
		;;
		5g|6g)
			hw=a
			case "$gen" in
				EHT) drvmode="11AEHT$width"; std="ac n ax be";;
				HE) drvmode="11AHE$width"; std="ac n ax";;
				VHT) drvmode="11ACVHT$width"; std="ac n";;
				HT) drvmode="11NAHT$width"; std="n";;
				NOHT) drvmode="11A"; std=;;
			esac
		;;
	esac

	if [ "$band" = 5g ]; then
		if [ "$ch" -ge 149 ]; then base=149; else base=36; fi
		[ "$ch" -ge 100 ] && [ "$ch" -lt 149 ] && base=100
		# 160 MHz does not exist above channel 128 in the 5.5 GHz band, and this radio has no 160 MHz block at 149
		[ "$width" = 160 ] && [ "$ch" -ge 132 ] && { width=80; drvmode="${drvmode%160}80"; }
		case "$(((ch - base) / 4 % 2))" in 0) sec=+;; *) sec=-;; esac
	elif [ "$band" = 6g ]; then
		base=1
	fi

	if [ "$hw" = a ] && [ -n "$std" ] && [ "$gen" != HT ]; then
		span=$((width / 5))		# in channel numbers: 20 MHz = 4
		seg=0
		if [ "$ch" -gt 0 ]; then
			seg=$((base + (ch - base) / span * span + span / 2 - 2))
			# overlapping 320 MHz blocks: channels 33-93 use the block that ends at 93, the only one allowed in most regions
			[ "$width" = 320 ] && [ "$ch" -ge 33 ] && [ "$ch" -le 93 ] && seg=63
		fi
		case "$width" in
			20|40) up=0;;
			80) up=1;;
			160) up=2;;
			320) up=4;;
		esac
		case "$gen" in EHT) gen=eht;; HE) gen=he;; VHT) gen=vht;; esac
		oper="${gen}_oper_chwidth=$up${N}${gen}_oper_centr_freq_seg0_idx=$seg"
		[ "$gen" = eht ] && [ "$width" -gt 20 ] && oper="$oper${N}punct_bitmap=0xffff"
		[ "$band" = 6g ] && case "$width" in
			20) oper="op_class=131$N$oper"; [ "$ch" = 2 ] && oper="op_class=136$N${oper#*$N}";;
			40) oper="op_class=132$N$oper";;
			80) oper="op_class=133$N$oper";;
			160) oper="op_class=134$N$oper";;
			320) oper="op_class=137$N$oper";;
		esac
	fi
	bw="$width"
}

# settings of the whole radio
radio_setup() {
	local v tx rx

	json_get_vars country beamforming txantenna rxantenna txchainmask rxchainmask background_radar macaddr distance
	set_default background_radar 1

	[ -s /tmp/sysinfo/be85_region ] && {
		read -r v < /tmp/sysinfo/be85_region
		[ -n "$country" ] && [ "$country" != "$v" ] && log "country $country ignored, the radios were started for region $v"
		country="$v"
	}
	[ -n "$country" ] && qset "$radio_dev" setCountry "$country"
	[ "${beamforming:-1}" = 0 ] && {
		su_beamformer=0 su_beamformee=0 mu_beamformer=0 mu_beamformee=0
		he_su_beamformer=0 he_su_beamformee=0 he_mu_beamformer=0
	}
	qset "$radio_dev" bsta_fixed_idmask 255
	tx="${txantenna:-$txchainmask}"; rx="${rxantenna:-$rxchainmask}"
	case "$tx" in ""|all|4294967295) tx=15;; *) tx=$((tx & 15));; esac
	case "$rx" in ""|all|4294967295) rx=15;; *) rx=$((rx & 15));; esac
	[ "$tx" -gt 0 ] && [ "$(cat "$RUN/$radio_dev.tx" 2>/dev/null || echo 15)" != "$tx" ] && {
		qset "$radio_dev" txchainmask "$tx"; echo "$tx" > "$RUN/$radio_dev.tx"
	}
	[ "$rx" -gt 0 ] && [ "$(cat "$RUN/$radio_dev.rx" 2>/dev/null || echo 15)" != "$rx" ] && {
		qset "$radio_dev" rxchainmask "$rx"; echo "$rx" > "$RUN/$radio_dev.rx"
	}
	qset "$radio_dev" tpscale 0
	qset "$radio_dev" set_bcnburst 1
	qset "$radio_dev" enable_ol_stats 1		# without it every client shows 6 Mbit/s and no signal
	case "$band" in
		5g) qset "$radio_dev" preCACEn "$background_radar"; qset "$radio_dev" pCACTimeout 60;;
		6g) qset "$radio_dev" dcs_enable 0; qset "$radio_dev" acs_6g_only_psc 1; qset "$radio_dev" acs_6g_psc 1;;
	esac
	qset "$radio_dev" sIgmpDscpOvrid 1
	qset "$radio_dev" sIgmpDscpTidMap 6
	qset "$radio_dev" txbf_snd_int 100
	qset "$radio_dev" obss_rssi_th 35
	qset "$radio_dev" obss_rxrssi_th 35
	qset "$radio_dev" dbdc_enable 0
	qset "$radio_dev" no_vlan 1
	qset "$radio_dev" discon_time 10
	qset "$radio_dev" reconfig_time 60
	ip link set dev "$radio_dev" up
}

vif_name() {	# n-th interface of the radio: ath1, ath11, ath12 ...
	if [ "$1" -eq 0 ]; then echo "ath$idx"; else echo "ath$idx$1"; fi
}

mld_mac() {	# one address per group, the same on every radio; the first one follows the radio addresses
	local base n=0 g
	base="$(cat /tmp/sysinfo/be85_mac 2>/dev/null)"
	[ -n "$base" ] || base="$(cat /sys/class/net/wifi0/address)"
	for g in $(uci -q show wireless | sed -n "s/^wireless\.[^=]*\.mlo_group='\(.*\)'$/\1/p" | sort -u); do
		[ "$g" = "$1" ] && break
		n=$((n + 1))
	done
	base="$(macaddr_add "$base" 5)"
	[ "$n" -eq 0 ] || base="$(printf '%02x' $(((0x${base%%:*} ^ (n << 2)) & 0xfc | 2))):${base#*:}"
	echo "$base"
}

solo_mac() {	# MLD address of the n-th interface of this radio when it is in no group; differs from all group addresses
	local base n=$((idx * 16 + $1))
	base="$(cat /tmp/sysinfo/be85_mac 2>/dev/null)"
	[ -n "$base" ] || base="$(cat /sys/class/net/wifi0/address)"
	base="$(macaddr_add "$base" 6)"
	echo "$(printf '%02x' $(((0x${base%%:*} ^ (n << 2)) & 0xfc | 2))):${base#*:}"
}

vif_create() {
	local _w1="$1" iftype=__ap wmode=ap mld= num

	json_select config
	json_get_vars mode ifname macaddr wds mlo_group
	set_default wds 0
	case "$mode" in
		ap) ;;
		sta) iftype=managed; wmode=sta;;
		*)
			wireless_setup_vif_failed UNSUPPORTED_MODE
			json_select ..
			return
		;;
	esac
	[ -n "$ifname" ] || ifname="$(vif_name "$vif_n")"
	json_add_string _ifname "$ifname"
	vif_n=$((vif_n + 1))

	wlanconfig "$ifname" create wlandev "$radio_dev" wlanmode "$wmode" ${macaddr:+wlanaddr "$macaddr"} -cfg80211 > /dev/null 2>&1
	[ "$mode" = ap ] && [ -n "$mlo_group" ] && [ "$(mlo_members "$mlo_group")" -gt 1 ] && mld="$(mld_mac "$mlo_group")"
	# The driver does not start a Wi-Fi 7 access point without an MLD address ("Non MLO 11BE AP operation is not allowed").
	# Outside a group it becomes an MLD with one link, as in the stock firmware.
	[ "$mode" = ap ] && [ -z "$mld" ] && case " $std " in *" be "*)
		mlo_group="solo.$ifname"; mld="$(solo_mac $((vif_n - 1)))"
		json_add_string mlo_group "$mlo_group"
	;; esac
	iw phy "$phy" interface add "$ifname" type "$iftype" ${mld:+mld_addr "$mld"} 2>&1 | logger -t qca-wlan
	[ -d "/sys/class/net/$ifname" ] || {
		log "cannot create $ifname"
		wireless_setup_vif_failed IFUP_ERROR
		json_select ..
		return
	}
	[ -n "$mld" ] && {
		mkdir -p "$RUN/mlo/$mlo_group"
		echo "$link_id $(cat "/sys/class/net/$ifname/address") $ifname $mld" > "$RUN/mlo/$mlo_group/$radio_dev"
	}
	if [ -z "$radio_vif" ]; then
		# mode and channel belong to the radio, the driver takes them from its first interface
		radio_vif="$ifname"
		qset "$ifname" mode "$drvmode"
		if [ "$band" = 6g ]; then num=3; else num=0; fi
		cfg80211tool "$ifname" channel "$channel" "$num" 0 0 > /dev/null 2>&1
	fi
	vif_params
	json_select ..
}

# driver settings of one interface
vif_params() {
	local v m list

	json_get_vars hidden uapsd isolate maxassoc macfilter macfile dtim_period ieee80211k ieee80211v bss_transition \
		multicast_to_unicast_all max_inactivity proxy_arp
	json_get_values maclist maclist
	set_default hidden 0
	set_default uapsd 1
	set_default ieee80211k 0
	set_default multicast_to_unicast_all 0

	if [ "$noscan" = 1 ] || [ "$band" != 2g ]; then v=1; else v=0; fi
	qset "$ifname" disablecoext "$v"
	[ "$wds" = 1 ] && iw "$ifname" set 4addr on > /dev/null 2>&1
	qset "$ifname" wds "$wds"
	qset "$ifname" backhaul 0
	qset "$ifname" extap 0
	qset "$ifname" hide_ssid "$hidden"
	[ "$hidden" = 1 ] && qset "$ifname" dynamicbeacon 0
	[ "$band" = 6g ] && qset "$ifname" en_6g_sec_comp 1
	qset "$ifname" uapsd "$uapsd"
	qset "$ifname" stafwd 0
	[ "$mode" = ap ] && {
		[ -n "$beacon_int" ] && qset "$ifname" bintval "$beacon_int"
		[ -n "$dtim_period" ] && qset "$ifname" dtim_period "$dtim_period"
		[ "${maxassoc:-0}" -gt 0 ] && qset "$ifname" maxsta "$maxassoc"
		[ "${max_inactivity:-0}" -gt 0 ] && qset "$ifname" inact "$max_inactivity"
		[ "$multicast_to_unicast_all" = 1 ] && qset "$ifname" mcastenhance 5
		[ "${proxy_arp:-0}" = 1 ] && qset "$ifname" proxyarp 1
		[ "$band" = 6g ] || qset "$ifname" enablertscts 0x11
		[ "$ieee80211k" = 1 ] && qset "$ifname" rrm 1
		qset "$ifname" wnm 1

		case "$macfilter" in allow) m=1;; deny) m=2;; *) m=;; esac
		[ -n "$m" ] && {
			[ -n "$macfile" ] && [ -f "$macfile" ] && maclist="$maclist $(cat "$macfile")"
			qset "$ifname" maccmd 3
			for v in $maclist; do qset "$ifname" addmac "$v"; done
			qset "$ifname" maccmd "$m"
		}
		for v in vhtsubfee:$su_beamformee vhtsubfer:$su_beamformer vhtmubfer:$mu_beamformer vhtmubfee:$mu_beamformee \
			he_subfee:$he_su_beamformee he_subfer:$he_su_beamformer he_mubfer:$he_mu_beamformer \
			set_eht_su_bfme:$he_su_beamformee set_eht_su_bfmr:$he_su_beamformer set_eht_mu_bfmr:$he_mu_beamformer; do
			qset "$ifname" "${v%%:*}" "${v##*:}"
		done
		acs_limit
	}
	qset "$ifname" set_eht_dlofdma_bf 0
	qset "$ifname" he_dlofdma_bf 0
	qset "$ifname" mscs 0
	qset "$ifname" scs 0
	qset "$ifname" dscp_action_policy 0
	[ -n "$mld" ] && qset "$ifname" mlo_link_rej 1
}

# "channels": automatic selection only among these
acs_limit() {
	local all c block=

	[ "$channel" = 0 ] && [ -n "$channels" ] || return
	all="$(iw phy "$phy" info | sed -n 's/^.*MHz \[\([0-9]*\)\].*dBm.*$/\1/p')"
	for c in $all; do
		in_list "$c" "$channels" || block="$block${block:+,}$c"
	done
	[ -n "$block" ] || return
	if [ "$band" = 6g ]; then c=3; else c=0; fi
	wifitool "$ifname" block_acs_channel -band "$c" "$block" > /dev/null 2>&1
}

in_list() {	# 40 in "36-48 100"
	local r
	for r in $2; do
		[ "$1" -ge "${r%%-*}" ] && [ "$1" -le "${r##*-}" ] && return 0
	done
	return 1
}

# Left out: options which exist only in OpenWrt's hostapd, those this driver handles itself (see vif_params), and
# defaults of hostapd.sh which the stock firmware never sets (a failing QoS map, for example, stops the whole BSS).
filter_conf() {
	local drop="airtime_[a-z_]*|snoop_iface|ft_iface|iapp_interface|dynamic_own_ip_addr|vlan_no_bridge|vlan_tagged_interface"
	drop="$drop|mcast_rate|noscan|wds_bridge|accept_mac_file|deny_mac_file|ctrl_interface_group"
	drop="$drop|bss_load_update_period|chan_util_avg_period|preamble"
	[ "${iw_enabled:-0}" = 1 ] || drop="$drop|qos_map_set"
	[ "${dynamic_vlan:-0}" = 0 ] && drop="$drop|dynamic_vlan|vlan_naming|vlan_file|vlan_bridge"
	[ "${ieee80211r:-0}" = 1 ] || [ "${rsn_preauth:-0}" = 1 ] || drop="$drop|bridge"
	sed -E -e "/^($drop)=/d" -e '/^(skip_inactivity_poll|multi_ap|macaddr_acl|wpa_disable_eapol_key_retries)=[01]$/{/=1$/!d}' \
		-e '/^macaddr_acl=1$/d' ${sae_6g:+-e 's/^sae_pwe=2$/sae_pwe=1/'}
}

# Forwarding between clients of one BSS: either the driver does it (ap_bridge 1), or the bridge with hairpin mode, when
# netifd turns multicast into unicast there.  Same decision as system_bridge_set_wireless() in netifd, otherwise clients
# would see duplicates or not reach each other.
_wireless_set_brsnoop_isolation() {
	local network="$1" isolate proxy_arp multicast_to_unicast

	json_get_vars isolate proxy_arp multicast_to_unicast
	[ "${isolate:-0}" -gt 0 ] || [ -z "$network_bridge" ] && return
	[ "${multicast_to_unicast:-${network:-1}}" -gt 0 ] || [ "${proxy_arp:-0}" -gt 0 ] && json_add_boolean isolate 1
}

# Number of radios that take part in an MLD, 0 if the settings of the links do not match (TP-Link's scripts check the same)
mlo_members() {
	local sec dev n=0 first= cur o devs=

	for sec in $(uci -q show wireless | sed -n "s/^wireless\.\([^.=]*\)\.mlo_group='$1'$/\1/p"); do
		dev="$(uci -q get "wireless.$sec.device")"
		[ "$(uci -q get "wireless.$sec.disabled")" = 1 ] || [ "$(uci -q get "wireless.$dev.disabled")" = 1 ] && continue
		case "$(uci -q get "wireless.$dev.htmode")" in EHT*) ;; *) continue;; esac
		case " $devs " in *" $dev "*) log "MLO group $1: two interfaces on $dev"; echo 0; return;; esac
		devs="$devs $dev"
		cur=
		for o in ssid encryption key sae_pwe ieee80211w; do cur="$cur|$(uci -q get "wireless.$sec.$o")"; done
		[ -z "$first" ] && first="$cur"
		[ "$cur" = "$first" ] || { log "MLO group $1: SSID, encryption or key differ between the radios, MLO is off"; echo 0; return; }
		n=$((n + 1))
	done
	echo $n
}

mlo_conf() {	# all links of the group that exist now
	local dir="$RUN/mlo/$1" f id mac ids macs mld

	for f in "$dir"/wifi*; do
		[ -f "$f" ] || continue
		read -r id mac _ mld < "$f"
		ids="$ids${ids:+ }$id"; macs="$macs${macs:+ }$mac"
	done
	echo "mld_link_macs=$macs${N}mld_link_ids=$ids${N}mld_mac_addr=$mld"
}

# netifd kills the teardown of a radio when it is restarted itself: forget links that no longer exist, otherwise the first
# radio does not wait for the others.
mlo_prune() {
	local f id mac dev mld

	for f in "$RUN"/mlo/*/wifi*; do
		[ -f "$f" ] || continue
		read -r id mac dev mld < "$f"
		[ -d "/sys/class/net/$dev" ] && [ -f "/var/run/hostapd-$dev.conf" ] || rm -f "$f" "${f%/*}/pending.${f##*/}"
	done
}

# All links must exist before the first one starts, as in the stock firmware: the driver brings up the links of an MLD
# together.  The radio that comes last starts the others; if one does not come, the rest starts without it.
mlo_wait() {
	[ -n "$mlo_group" ] && [ -f "$RUN/mlo/$mlo_group/$radio_dev" ] || return 1
	[ "$(ls "$RUN/mlo/$mlo_group" | grep -c '^wifi')" -lt "$(mlo_members "$mlo_group")" ] || return 1
	local id
	id="$(cut -d' ' -f1 /proc/uptime)"	# a timer from before a restart must not act on a new wait
	echo "$id" > "$RUN/mlo/$mlo_group/pending.$radio_dev"
	log "$ifname waits for the other links of MLO group $mlo_group"
	(
		exec > /dev/null 2>&1 9>&-	# without the lock of the setup, which goes on
		sleep "${MLO_TIMEOUT:-60}"
		wlan_lock
		[ "$(cat "$RUN/mlo/$mlo_group/pending.$radio_dev" 2>/dev/null)" = "$id" ] && {
			rm -f "$RUN/mlo/$mlo_group/pending.$radio_dev"
			log "MLO group $mlo_group is incomplete, starting $ifname alone"
			wpa_global $HOSTAPD_GLOBAL "ADD bss_config=$ifname:/var/run/hostapd-$ifname.conf"
			ip link set dev "$ifname" up
		}
		wlan_unlock
	) &
	return 0
}

hostapd_conf_vif() {
	local ht vht s sae_6g conf="/var/run/hostapd-$ifname.conf"

	[ "$band" = 6g ] && sae_6g=1		# 6 GHz: hash-to-element only
	bss_opts=		# not "bss_conf": that is a local variable of the function below
	hostapd_set_bss_options bss_opts "$phy" "$vif" || return 1
	ht="$(cat "/sys/class/net/$ifname/cfg80211_htcaps" 2>/dev/null)"
	vht="$(cat "/sys/class/net/$ifname/cfg80211_vhtcaps" 2>/dev/null)"
	case "$band:$bw" in
		6g:*) ;;
		*:20) case "$band:$std" in 2g:*|5g:n) ht="${ht}[HT20]";; esac; [ "$short_gi_20" = 1 ] && ht="${ht}[SHORT-GI-20]";;
		*) if [ "$channel" = 0 ]; then
				[ "$band:$bw" = 5g:40 ] && ht="${ht}[HT40+][HT40-]"
			else
				ht="${ht}[HT40$sec]"
			fi
			[ "$short_gi_40" = 1 ] && ht="${ht}[SHORT-GI-40]";;
	esac
	{
		echo "driver=nl80211"
		echo "interface=$ifname"
		echo "logger_syslog=127${N}logger_syslog_level=${log_level:-2}${N}logger_stdout=127${N}logger_stdout_level=${log_level:-2}"
		echo "channel=$channel"
		for s in $std; do echo "ieee80211$s=1"; done
		[ -n "$oper" ] && echo "$oper"
		[ -n "$std" ] && [ -n "$ht" ] && echo "ht_capab=$ht"
		case " $std " in *" ac "*) [ -n "$vht" ] && echo "vht_capab=$vht";; esac
		echo "hw_mode=$hw"
		[ -n "$beacon_int" ] && echo "beacon_int=$beacon_int"
		echo "dtim_period=${dtim_period:-1}"		# as in the stock firmware; 2 doubles the wake-up delay of sleeping phones
		[ "$band" = 6g ] && echo "acs_exclude_6ghz_non_psc=1"
		echo "pasn_noauth=1${N}owe_ptk_workaround=1"
		[ -f "$RUN/mlo/$mlo_group/$radio_dev" ] && [ -n "$mlo_group" ] && mlo_conf "$mlo_group"
		echo "$bss_opts" | filter_conf
		[ "$band" = 6g ] && echo "sae_groups=19 20"
		# fast transition needs a name for this access point
		[ "${ieee80211r:-0}" = 1 ] && case "$bss_opts" in *nas_identifier=*) ;; *) echo "nas_identifier=$(tr -d : < "/sys/class/net/$ifname/address")";; esac
		[ "$wds" = 1 ] && echo "wds_sta=1${network_bridge:+${N}wds_bridge=$network_bridge}"
		json_get_values opts hostapd_bss_options
		for s in $opts; do echo "$s"; done
	} > "$conf"
	chmod 600 "$conf"
}

vif_start() {
	local r

	json_select config
	json_get_vars mode _ifname wds mlo_group dtim_period ieee80211r rsn_preauth start_disabled
	ifname="$_ifname"
	set_default wds 0
	[ -n "$ifname" ] && [ -d "/sys/class/net/$ifname" ] || { json_select ..; return; }

	vif="$1"
	if [ "$mode" = ap ]; then
		json_get_vars isolate wpa_psk_file iw_enabled dynamic_vlan
		json_select ..
		[ -z "$wpa_psk_file" ] && hostapd_set_psk "$ifname"	# wifi-station sections
		json_select config
		hostapd_conf_vif || { json_select ..; return; }
		qset "$ifname" ap_bridge "$((${isolate:-0} ^ 1))"
		if mlo_wait; then r=OK; else r="$(wpa_global $HOSTAPD_GLOBAL "ADD bss_config=$ifname:/var/run/hostapd-$ifname.conf")"; fi
		[ "$r" = OK ] || {
			log "hostapd refused $ifname: $r"
			wireless_setup_vif_failed HOSTAPD_START_FAILED
			json_select ..
			return
		}
	else
		wpa_supplicant_prepare_interface "$ifname" nl80211 || { json_select ..; return; }
		wpa_supplicant_add_network "$ifname"
		wpa_cli -g $SUPPLICANT_GLOBAL interface_add "$ifname" "/var/run/wpa_supplicant-$ifname.conf" nl80211 /var/run/wpa_supplicant \
			"" ${network_bridge:+"$network_bridge"} > /dev/null 2>&1
	fi
	ip link set dev "$ifname" up
	qset "$ifname" rts "${rts:-2347}"
	[ -n "$frag" ] && iw phy "$phy" set frag "$frag" > /dev/null 2>&1
	[ "$band" = 2g ] && qset "$ifname" 11ngvhtintop 1
	json_select ..
	wireless_add_vif "$1" "$ifname"
}

# (Re)start the links of an MLD on the other radios, now that this one is there.  When the driver stops one link it stops the
# whole MLD: if a link was already running, all of them start again, this radio's first.
mlo_refresh() {
	local g f id mac dev mld conf new own others running

	for g in "$RUN"/mlo/*; do
		[ -f "$g/$radio_dev" ] && [ ! -f "$g/pending.$radio_dev" ] || continue
		new="$(mlo_conf "${g##*/}")"
		own= others= running=
		for f in "$g"/wifi*; do
			[ -f "$f" ] || continue
			read -r id mac dev mld < "$f"
			conf="/var/run/hostapd-$dev.conf"
			[ -f "$conf" ] && [ -d "/sys/class/net/$dev" ] || continue
			[ "$f" = "$g/$radio_dev" ] && { own="$dev"; continue; }
			{ grep -v '^mld_' "$conf"; echo "$new"; } > "$conf.new" && chmod 600 "$conf.new" && mv "$conf.new" "$conf"
			[ -f "$g/pending.${f##*/}" ] || running="$running $dev"
			rm -f "$g/pending.${f##*/}"
			others="$others $dev"
		done
		[ -n "$others" ] || continue
		[ -n "$running" ] && for dev in $running $own; do wpa_global $HOSTAPD_GLOBAL "REMOVE $dev" > /dev/null; done
		for dev in ${running:+$own} $others; do
			wpa_global $HOSTAPD_GLOBAL "ADD bss_config=$dev:/var/run/hostapd-$dev.conf" > /dev/null
			ip link set dev "$dev" up
		done
	done
}

# This driver takes the nl80211 value as dBm (not mBm) and reacts to "fixed" only; 0 returns to the default.  The value is
# an upper limit: the board data and the regulatory database of the region always stay in force.
set_power() {
	local f d
	for f in /sys/class/net/ath*; do
		d="${f##*/}"
		[ "$(cat "$f/parent" 2>/dev/null)" = "$radio_dev" ] || continue
		iw dev "$d" set txpower fixed "${txpower:-0}" 2>&1 | logger -t qca-wlan
		return		# one limit for the whole radio
	done
}

# Interrupts of the direct path between the radios and the packet engine: cores 2 and 1 in turn, like the stock script
# qca-nss-ppe-ds.  They exist as soon as the radios run; without this all of them stay on core 0.
ds_irqs() {
	local g i n
	for g in edma_ppeds_rxdesc edma_ppeds_rxfill edma_ppeds_txcmpl ppe_wbm_rel reo2ppe ppe2tcl; do
		n=0
		for i in $(sed -n "s/^ *\([0-9]*\):.*$g.*/\1/p" /proc/interrupts); do
			echo $((4 >> n % 2)) > "/proc/irq/$i/smp_affinity"
			n=$((n + 1))
		done
	done 2>/dev/null
}

radio_down() {
	local f d

	for f in /sys/class/net/ath*; do
		d="${f##*/}"
		[ "$(cat "$f/parent" 2>/dev/null)" = "$radio_dev" ] || continue
		[ -f "/var/run/hostapd-$d.conf" ] && wpa_global $HOSTAPD_GLOBAL "REMOVE $d" > /dev/null
		[ -f "/var/run/wpa_supplicant-$d.conf" ] && wpa_cli -g $SUPPLICANT_GLOBAL interface_remove "$d" > /dev/null 2>&1
		ip link set dev "$d" down
		iw dev "$d" del > /dev/null 2>&1
		rm -f "/var/run/hostapd-$d.conf" "/var/run/wpa_supplicant-$d.conf"
	done
	rm -f "$RUN"/mlo/*/"$radio_dev" "$RUN"/mlo/*/"pending.$radio_dev"
	rm -f "/var/run/hostapd-$phy.conf"
}

drv_mac80211_setup() {
	local radio_dev phy idx band hwmode link_id drvmode std hw oper sec bw radio_vif vif_n=0 cc i f v

	json_select config
	find_radio || {
		json_select ..
		logger -t qca-wlan "$1: radio not found, is the driver loaded?"
		wireless_set_retry 1
		wireless_setup_failed PHY_NOT_FOUND
		return 1
	}
	json_get_vars channel htmode noscan beacon_int rts frag txpower log_level \
		su_beamformer:1 su_beamformee:1 mu_beamformer:1 mu_beamformee:1 he_su_beamformer:1 he_su_beamformee:1 he_mu_beamformer:1 \
		short_gi_20:1 short_gi_40:1
	json_get_values channels channels
	set_default noscan 0
	json_select ..

	mkdir -p "$RUN/mlo"
	for i in 1 2 3 4 5 6 7 8 9 10; do
		[ -S $HOSTAPD_GLOBAL ] && [ -S $SUPPLICANT_GLOBAL ] && break
		sleep 1
	done

	wlan_lock
	radio_down
	mlo_prune
	channel_setup
	json_select config
	radio_setup
	json_select ..
	wireless_set_data phy="$phy"

	for_each_interface "ap sta adhoc mesh monitor" vif_create
	for_each_interface "ap sta" vif_start
	set_power
	mlo_refresh
	ds_irqs
	# one file per radio in the format OpenWrt's libiwinfo reads
	: > "/var/run/hostapd-$phy.conf"
	chmod 600 "/var/run/hostapd-$phy.conf"
	for f in /var/run/hostapd-ath"$idx"*.conf; do
		[ -f "$f" ] && cat "$f" >> "/var/run/hostapd-$phy.conf"
	done
	wlan_unlock

	v="$(cat /var/run/hostapd-global.pid 2>/dev/null)"
	[ -n "$v" ] && wireless_add_process "$v" "$(readlink "/proc/$v/exe")" 1 1
	wireless_set_up
}

drv_mac80211_teardown() {
	local radio_dev phy idx band hwmode link_id

	json_select config
	find_radio
	json_select ..
	[ -n "$radio_dev" ] || return 0
	wlan_lock
	radio_down
	wlan_unlock
}

drv_mac80211_cleanup() {
	hostapd_common_cleanup
}

add_driver mac80211
