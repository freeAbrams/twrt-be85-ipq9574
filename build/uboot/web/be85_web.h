/*
 * BE85 recovery web page: interface between the web server (failsafe/) and the rest of the second stage.
 *
 * SPDX-License-Identifier:	GPL-2.0+
 */
#ifndef BE85_WEB_H
#define BE85_WEB_H

#define WEB_UPLOAD_ADDR		0x60000000	/* same address as in the serial console instructions */
#define WEB_UPLOAD_MAX		(64 << 20)

/* web server */
extern int be85_web_running;
int be85_web_run(ulong idle_limit);		/* returns 1 after idle_limit ms without a request (0 = never), 0 after a key on the console */
int be85_web_rx(uchar *frame, int len);		/* net_process_received_packet() */
void be85_web_yield(void);			/* long flash operations: keep the connections alive */
int be85_web_ctrlc(void);			/* "stop" button of the terminal */
int be85_log(const char *s, int n);		/* console output; returns 1 when it must not be printed */
void be85_progress(ulong done, ulong total);	/* total = 0: add to done */

/* DHCP server */
void be85_dhcp_start(void);			/* a cable was connected */
void be85_dhcp_poll(void);
int be85_dhcp_rx(const u8 *frame, int len);
const char *be85_dhcp_state(void);

/* policy, be85_boot2.c */
int be85_pkg_describe(const void *fit, size_t len, char *json, int size);
int be85_info(char *json, int size);
int be85_setting(const char *name, const char *value);
int be85_factory_reset(void);
int nm_upgradeFirmware(char *buf, int size);
void be85_led(int r, int g, int b);

/* Ethernet driver */
extern int be85_port_speed[6];			/* Mbit/s, 0 = no link */
void be85_eth_stop(void);			/* no more DMA, before another system starts */

int be85_smem_part(int i, char *name, u32 *start, u32 *size);
#endif
