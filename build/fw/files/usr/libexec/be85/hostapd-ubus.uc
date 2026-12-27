// The QCA hostapd has no ubus support.  This publishes the "hostapd.<interface>" objects that LuCI and other OpenWrt
// programs expect and answers them through hostapd_cli.
'use strict';
import { popen, lsdir, readfile } from 'fs';
import { connect } from 'ubus';
import * as uloop from 'uloop';

const DIR = '/var/run/hostapd';
let objects = {};

function cli(ifname, ...args) {
	for (let a in args)
		if (!match(a, /^[0-9A-Za-z:=_. -]+$/))
			return '';
	const p = popen(`/usr/sbin/hostapd_cli -p ${DIR} -i ${ifname} ${join(' ', args)} 2>/dev/null`);
	const out = p ? p.read('all') : '';
	p?.close();
	return out ?? '';
}

function keyvals(text) {
	let r = {};
	for (let l in split(text, '\n')) {
		const m = match(l, /^([^=]+)=(.*)$/);
		if (m) r[m[1]] = m[2];
	}
	return r;
}

function stations(ifname) {	// what the driver itself knows
	const p = popen(`/usr/sbin/wlanconfig ${ifname} list sta 2>/dev/null`);
	const out = p ? p.read('all') : '';
	p?.close();
	let r = {}, mac;
	for (let l in split(out ?? '', '\n')) {
		const m = match(l, /^(([0-9a-f]{2}:){5}[0-9a-f]{2}) +([0-9]+) +[0-9]+ +[0-9]+M +[0-9]+M +(-?[0-9]+)/);
		if (m) { mac = m[1]; r[mac] = { aid: +m[3], snr: +m[4], mode: match(l, /IEEE80211_MODE_([0-9A-Z_]+)/)?.[1] ?? '' }; }
		else if (mac && match(l, /^[ \t]*MLO[ \t]*: Yes/)) r[mac].mlo = true;
	}
	return r;
}

function clients(ifname) {
	let r = {}, mac, text = '';
	// The driver logs an error for every MLO station hostapd asks it about, and LuCI asks every five seconds.  So hostapd is
	// asked only about the others; it has no counters for MLO stations anyway.
	const known = stations(ifname);
	for (let a, v in known)
		if (!v.mlo) text += cli(ifname, 'sta', a) + '\n';
	if (!length(known)) text = cli(ifname, 'all_sta');
	for (let l in split(text, '\n')) {
		if (match(l, /^([0-9a-f]{2}:){5}[0-9a-f]{2}$/)) { mac = l; r[mac] = {}; continue; }
		const m = match(l, /^([^=]+)=(.*)$/);
		if (m && mac) r[mac][m[1]] = m[2];
	}
	let c = {};
	for (let a, v in r) {
		const f = v.flags ?? '';
		c[a] = {
			auth: index(f, '[AUTH]') >= 0, assoc: index(f, '[ASSOC]') >= 0, authorized: index(f, '[AUTHORIZED]') >= 0,
			wmm: index(f, '[WMM]') >= 0, mfp: index(f, '[MFP]') >= 0, ht: index(f, '[HT]') >= 0, vht: index(f, '[VHT]') >= 0,
			he: index(f, '[HE]') >= 0, eht: index(f, '[EHT]') >= 0, aid: +(v.aid ?? 0), signal: +(v.signal ?? 0),
			bytes: { rx: +(v.rx_bytes ?? 0), tx: +(v.tx_bytes ?? 0) }, packets: { rx: +(v.rx_packets ?? 0), tx: +(v.tx_packets ?? 0) }
		};
	}
	for (let a, v in known)
		if (v.mlo)
			c[a] = {
				auth: true, assoc: true, authorized: true, wmm: true, mfp: true, ht: false, vht: false, he: true,
				eht: index(v.mode, 'EHT') >= 0, aid: v.aid, signal: v.snr > 0 ? v.snr - 95 : 0,
				bytes: { rx: 0, tx: 0 }, packets: { rx: 0, tx: 0 }
			};
	return c;
}

function methods(ifname) {
	const simple = (cmd) => ({ call: (req) => req.reply(index(cli(ifname, cmd), 'OK') >= 0 ? {} : null, 0) });
	return {
		get_clients: { call: (req) => req.reply({ freq: +(keyvals(cli(ifname, 'status')).freq ?? 0), clients: clients(ifname) }) },
		get_status: { call: function(req) {
			const s = keyvals(cli(ifname, 'status'));
			req.reply({ status: s.state, bssid: s['bssid[0]'], ssid: s['ssid[0]'], freq: +(s.freq ?? 0), channel: +(s.channel ?? 0), phy: s.phy });
		} },
		del_client: { args: { addr: '', reason: 0, deauth: false, ban_time: 0 }, call: function(req) {
			if (!match(req.args.addr ?? '', /^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$/))
				return 2;
			cli(ifname, req.args.deauth ? 'deauthenticate' : 'disassociate', req.args.addr);
			req.reply({});
		} },
		wps_start: simple('wps_pbc'), wps_cancel: simple('wps_cancel'),
		wps_status: { call: function(req) {
			const m = match(cli(ifname, 'wps_get_status'), /PBC Status: ([^\n]+)/);
			req.reply({ pbc_status: m?.[1] ?? 'Unknown' });
		} }
	};
}

uloop.init();
const conn = connect();
if (!conn) exit(1);

function scan() {
	let found = {};
	for (let f in lsdir(DIR) ?? [])
		if (match(f, /^ath[0-9]+$/))
			found[f] = true;
	for (let f in keys(found))
		if (!objects[f])
			objects[f] = conn.publish(`hostapd.${f}`, methods(f));
	for (let f in keys(objects))
		if (!found[f]) { objects[f].remove(); delete objects[f]; }
}
scan();
let timer;
timer = uloop.timer(3000, function() { scan(); timer.set(3000); });
uloop.run();
