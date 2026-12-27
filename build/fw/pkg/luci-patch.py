#!/usr/bin/env python3
"""LuCI wireless page: Wi-Fi 7 modes, MLO, beamforming, and options this driver cannot do removed.  usage: luci-patch.py <in> <out>"""
import sys
s = open(sys.argv[1]).read()
def rep(a, b, n=1):
    global s
    if s.count(a) != n: sys.exit('luci-patch: %d matches instead of %d for: %s' % (s.count(a), n, a[:90]))
    s = s.replace(a, b)
rep("""				'ax', 'AX', L.hasSystemFeature('hostapd', '11ax') && hwmodelist.ax
			];""", """				'ax', 'AX', L.hasSystemFeature('hostapd', '11ax') && hwmodelist.ax,
				'be', 'BE', hwmodelist.be
			];""")
rep("""					'HE160', '160 MHz', htmodelist.HE160
				]
			};""", """					'HE160', '160 MHz', htmodelist.HE160
				],
				'be': [
					'EHT20', '20 MHz', htmodelist.EHT20,
					'EHT40', '40 MHz', htmodelist.EHT40,
					'EHT80', '80 MHz', htmodelist.EHT80,
					'EHT160', '160 MHz', htmodelist.EHT160,
					'EHT320', '320 MHz', htmodelist.EHT320
				]
			};""")
rep("""					'6g', '6 GHz', this.channels['6g'].length > 3
				]
			};""", """					'6g', '6 GHz', this.channels['6g'].length > 3
				]
			};
			this.bands.be = this.bands.ax;""")
rep("""		if (/HE20|HE40|HE80|HE160/.test(htval))
			mode.value = 'ax';""", """		if (/EHT/.test(htval))
			mode.value = 'be';
		else if (/HE20|HE40|HE80|HE160/.test(htval))
			mode.value = 'ax';""")
# country: one setting for all radios, because the board data belongs to it
rep("""					o = ss.taboption('advanced', CBIWifiCountryValue, 'country', _('Country Code'));
					o.wifiNetwork = radioNet;
""", """					o = ss.taboption('advanced', CBIWifiCountryValue, 'country', _('Country Code'), _('Follows the radio region, see System / Deco BE85.'));
					o.wifiNetwork = radioNet;
					o.readonly = true;

					o = ss.taboption('advanced', form.Flag, 'beamforming', _('Beamforming'), _('Transmit beamforming for single and multiple users (VHT, HE and EHT), like the switch of the stock firmware.'));
					o.default = o.enabled;
					o.rmempty = false;
""")
i = s.index("					o = ss.taboption('advanced', form.Value, 'distance'"); j = s.index("					o = ss.taboption('advanced', form.Value, 'frag'")
s = s[:i] + s[j:]
rep("""				o.value('adhoc', _('Ad-Hoc'));
""", "")
rep("""					mode.value('mesh', '802.11s');
					mode.value('ahdemo', _('Pseudo Ad-Hoc (ahdemo)'));
					mode.value('monitor', _('Monitor'));
""", "")
# MLO: last option of the interface, so that everything else is already stored when it is written
k = s.index("		s.addModalOptions = function(s) {")
e = s.index("\n			});\n		};\n", k)
s = s[:e] + """

				if (hwtype == 'mac80211') {
					o = ss.taboption('general', form.Value, 'mlo_group', _('MLO group'),
						_('Wi-Fi 7 multi-link operation: interfaces with the same group name on different radios work as one network, a Wi-Fi 7 client uses them at the same time. All radios of a group need a BE mode. Name, security and network are copied to the other interfaces of the group when you save.'));
					o.optional = true;
					o.rmempty = true;
					o.forcewrite = true;
					o.placeholder = _('off');
					o.datatype = 'and(uciname,maxlength(15))';
					o.depends('mode', 'ap');
					o.depends('mode', 'ap-wds');
					uci.sections('wireless', 'wifi-iface').map(function(i) { return i.mlo_group })
						.filter(function(v, i, a) { return v && a.indexOf(v) == i })
						.concat(['mlo']).filter(function(v, i, a) { return a.indexOf(v) == i })
						.forEach(function(v) { o.value(v) });

					var mlo_peers = function(section_id, group) {
						return uci.sections('wireless', 'wifi-iface').filter(function(i) {
							return i['.name'] != section_id && i.mlo_group == group;
						});
					};

					o.validate = function(section_id, value) {
						if (!value)
							return true;

						var dev = uci.get('wireless', section_id, 'device');

						if (mlo_peers(section_id, value).some(function(i) { return i.device == dev }))
							return _('This radio already has an interface in the group');

						return true;
					};

					o.write = function(section_id, value) {
						uci.set('wireless', section_id, 'mlo_group', value);

						mlo_peers(section_id, value).forEach(function(i) {
							[ 'ssid', 'encryption', 'key', 'network', 'sae_pwe', 'ieee80211w', 'hidden', 'isolate',
							  'ieee80211r', 'mobility_domain', 'ft_over_ds', 'ft_psk_generate_local' ].forEach(function(opt) {
								var v = uci.get('wireless', section_id, opt);

								if (v != null)
									uci.set('wireless', i['.name'], opt, v);
								else
									uci.unset('wireless', i['.name'], opt);
							});
						});
					};
				}""" + s[e:]
open(sys.argv[2], 'w').write(s)
