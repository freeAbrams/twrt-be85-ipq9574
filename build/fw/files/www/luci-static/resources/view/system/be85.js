'use strict';
'require view';
'require form';
'require rpc';
'require uci';
'require ui';
'require poll';

const callStatus = rpc.declare({ object: 'be85', method: 'status', expect: { '': {} } });

function row(name, value) {
	return E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left', 'width': '33%' }, [ name ]), E('td', { 'class': 'td left' }, [ value ]) ]);
}

function table(st) {
	const layout = { merged: _('own system, second slot used for data'), dual: _('own system, stock firmware kept in the other slot') };
	const wifi = { loading: _('loading'), done: _('loaded'), off: _('not loaded, see the system log') };
	const deg = v => v ? '%.1f °C'.format(v / 1000) : '-';

	return E('table', { 'class': 'table' }, [
		row(_('System slot'), '%s (%s)'.format(st.slot ?? '-', layout[st.layout] ?? st.layout ?? '-')),
		row(_('Start confirmed'), st.bootcount ? _('not yet (%s)').format(st.bootcount) : _('yes')),
		row(_('Wi-Fi driver'), wifi[st.wifi] ?? '-'),
		row(_('Region in use'), st.region ?? '-'),
		row(_('MAC address'), st.mac ?? '-'),
		row(_('CPU temperature'), deg(st.cpu_temp)),
		row(_('Radio temperature'), (st.radio_temp ?? []).map(t => t ? '%d °C'.format(t) : '-').join(' / ') || '-')
	]);
}

return view.extend({
	load: function() {
		return Promise.all([ callStatus(), uci.load('be85') ]);
	},

	render: function(data) {
		const st = data[0], box = E('div', { 'class': 'cbi-section' }, [ table(st) ]);
		const m = new form.Map('be85', _('Deco BE85'), _('Settings that exist only on this device.'));
		let s, o;

		s = m.section(form.NamedSection, 'radio', 'radio', _('Radio region'));
		o = s.option(form.ListValue, 'region', _('Region'),
			_('Selects the power tables and channel rules that TP-Link measured for the version sold in that region, and the country code of all radios. Use the region in which the device is operated. Takes effect after a reboot.'));
		o.value('JP', _('Japan (JP)'));
		o.value('US', _('United States (US)'));
		o.rmempty = false;
		o.write = function(section_id, value) {
			return uci.load('wireless').then(function() {
				uci.set('be85', section_id, 'region', value);
				uci.sections('wireless', 'wifi-device', function(d) { uci.set('wireless', d['.name'], 'country', value) });

				if (value != st.region)
					ui.addNotification(null, E('p', _('The new region is used after the next reboot.')), 'info');
			});
		};

		poll.add(() => callStatus().then(n => box.replaceChildren(table(n))), 10);

		return m.render().then(node => E([], [
			node,
			E('h3', _('Status')), box
		]));
	}
});
