#!/bin/sh
# status LED: green, driven through sysfs; the board has no led-* aliases in its device tree
. /lib/functions/leds.sh

led_only() {
	local l
	for l in red blue yellow_mix blue_mix; do led_off $l; done
}
set_state() {
	led_only
	case "$1" in
		preinit) led_timer green 100 100;;
		failsafe) led_off green; led_timer red 50 50;;
		preinit_regular) led_timer green 200 200;;
		upgrade) led_off green; led_timer blue_mix 100 100;;
		done) led_on green;;
	esac
}
