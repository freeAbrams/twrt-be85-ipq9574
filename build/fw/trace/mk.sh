mk(){ # radio macdigit hwmode htmode channel vap-options radio-options
cat <<E
config wifi-device 'wifi$1'
	option type 'qcawificfg80211'
	option macaddr '02:BE:85:00:00:6$2'
	option hwmode '$3'
	option htmode '$4'
	option channel '$5'
	option country 'JP'
	option disabled '0'
$7
config wifi-iface 'v$1'
	option device 'wifi$1'
	option network 'lan'
	option mode 'ap'
	option ssid 'net$1'
$6

E
}
