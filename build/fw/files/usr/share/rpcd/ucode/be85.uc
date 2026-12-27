'use strict';
import { readfile, popen, glob } from 'fs';

const line = (f) => trim(readfile(f) ?? '') || null;
function out(cmd) { const p = popen(cmd); const r = p ? trim(p.read('all') ?? '') : ''; p?.close(); return r; }

return {
	be85: {
		status: {
			call: function() {
				const cmdline = readfile('/proc/cmdline') ?? '';
				let cpu = 0;
				for (let f in glob('/sys/class/thermal/thermal_zone*/temp'))
					cpu = max(cpu, +(line(f) ?? 0));
				let radio = [];
				if (line('/tmp/qca-wifi.state') == 'done')
					for (let i = 0; i < 3; i++)
						push(radio, +(match(out(`/usr/sbin/thermaltool -i wifi${i} -get 2>/dev/null`), /sensor temperature: *([0-9]+)/)?.[1] ?? 0));
				return {
					slot: match(cmdline, /be85\.slot=([0-9])/)?.[1], layout: match(cmdline, /be85\.layout=([a-z]+)/)?.[1],
					bootcount: +(out('fw_printenv -n bootcount 2>/dev/null') || 0), wifi: line('/tmp/qca-wifi.state'),
					region: line('/tmp/sysinfo/be85_region'), mac: line('/tmp/sysinfo/be85_mac'), cpu_temp: cpu, radio_temp: radio
				};
			}
		}
	}
};
