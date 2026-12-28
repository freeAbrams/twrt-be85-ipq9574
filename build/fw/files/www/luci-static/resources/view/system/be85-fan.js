'use strict';
'require view';
'require fs';
'require ui';
'require poll';

const modes = { 'auto': _('Automatic'), '0': _('0 (off)'), '1': '1', '2': '2', '3': '3' };

function status() {
	return fs.exec('/usr/sbin/fan', [ 'status' ]).then(r => {
		const st = {};
		for (let l of (r.stdout ?? '').trim().split('\n')) {
			const [ k, v ] = l.split(': ');
			st[k] = v;
		}
		return st;
	});
}

function run(args) {
	return fs.exec('/usr/sbin/fan', args).then(r => {
		if (r.code)
			throw new Error(r.stderr || r.stdout);
	});
}

const failed = e => ui.addNotification(null, E('p', _(e.message.trim())), 'error');

function row(name, value) {
	return E('tr', { 'class': 'tr' }, [ E('td', { 'class': 'td left', 'width': '33%' }, [ name ]), E('td', { 'class': 'td left' }, [ value ]) ]);
}

function table(st) {
	const deg = v => v ? v + ' °C' : '-';

	return E('table', { 'class': 'table' }, [
		row(_('Mode'), modes[st.mode] ?? '-'),
		row(_('Current level'), st.level ?? '-'),
		row(_('Speed'), '%s / %s rpm'.format(st.rpm1 ?? '-', st.rpm2 ?? '-')),
		row(_('CPU temperature'), deg(st.cpu)),
		row(_('Radio temperature'), [ st.radio0, st.radio1, st.radio2 ].map(deg).join(' / ')),
		row(_('10G port temperature'), deg(st.phy))
	]);
}

return view.extend({
	load: status,

	render: function(st) {
		const box = E('div', {}, [ table(st) ]);
		const update = () => status().then(n => box.replaceChildren(table(n)));
		const buttons = Object.keys(modes).map(m => E('button', {
			'class': 'btn cbi-button cbi-button-action',
			'style': 'margin-right:.5em',
			'click': ui.createHandlerFn(this, () => run([ m ])
				.then(() => new Promise(done => setTimeout(done, 3000))).then(update).catch(failed))
		}, [ modes[m] ]));

		// up and down temperature of level 1, 2 and 3, in the order of `fan limits`
		const inputs = (st.limits ?? '').split(' ').map(v => E('input', {
			'class': 'cbi-input-text', 'type': 'number', 'min': 30, 'max': 105, 'value': v, 'style': 'width:6em'
		}));
		const cell = c => E('td', { 'class': 'td left' }, [ c ]);
		const limits = E('table', { 'class': 'table' }, [
			E('tr', { 'class': 'tr table-titles' }, [ _('Level'), _('Speed up above (°C)'), _('Slow down below (°C)') ].map(t => E('th', { 'class': 'th left' }, [ t ])))
		].concat([ 1, 2, 3 ].map(n => E('tr', { 'class': 'tr' }, [ cell(String(n)), cell(inputs[2 * n - 2]), cell(inputs[2 * n - 1]) ]))));
		const save = E('button', {
			'class': 'btn cbi-button cbi-button-save',
			'click': ui.createHandlerFn(this, () => run([ 'limits' ].concat(inputs.map(i => i.value.trim())))
				.then(() => ui.addNotification(null, E('p', _('The new temperatures are in use.')), 'info')).then(update).catch(failed))
		}, [ _('Save') ]);

		poll.add(update, 5);

		return E([], [
			E('h2', _('Fan')),
			E('div', { 'class': 'cbi-map-descr' }, _('Automatic follows the temperatures. A fixed level is kept over reboots; if the device gets too hot, the fan still runs at full speed.')),
			E('div', { 'class': 'cbi-section' }, buttons),
			E('div', { 'class': 'cbi-section' }, [ box ]),
			E('div', { 'class': 'cbi-section' }, [
				E('h3', _('Temperatures of the automatic mode')),
				E('p', _('The hottest of CPU, radios and 10G port decides. The controller checks every 30 seconds and changes one level at a time.')),
				limits, save
			])
		]);
	},

	handleSave: null,
	handleSaveApply: null,
	handleReset: null
});
