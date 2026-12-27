/*
 * BE85 recovery web page: HTTP server on lwIP.
 *
 * lwIP, its options and the look of the page come from github.com/1980490718/u-boot-2016 ("failsafe"), the server itself
 * is new: requests may arrive in any segmentation, the flash is only touched from the main loop, never from a network
 * callback, and only the two firmware slots can be written (be85_boot2.c).
 *
 *   GET  /                     page
 *   GET  /api/status           upload and flash progress, ports, DHCP
 *   GET  /api/log?since=N      console output from byte N on, header X-Seq = next N
 *   GET  /api/parts            partition table
 *   GET  /backup?part=P[&raw=1]   content of a partition, or "full-flash"; raw = with the spare area, without ECC correction
 *   POST /api/upload           body = update package; answer after it was checked
 *   POST /api/flash            install the checked package
 *   POST /api/info             slots, volumes and settings (reads the flash)
 *   POST /api/set              body = name=value, a saved setting; no value = delete it
 *   POST /api/wipe             factory reset
 *   POST /api/cmd              body = console command
 *   POST /api/stop             stop the running command
 *   POST /api/restart
 * Every POST needs the header "X-BE85: 1".  Other web sites cannot send it, so they cannot make a browser flash the unit.
 *
 * SPDX-License-Identifier:	GPL-2.0+
 */
#define icmp_hdr uboot_icmp_hdr		/* net.h and lwIP both have these */
#define ip_hdr uboot_ip_hdr
#include <common.h>
#include <command.h>
#include <console.h>
#include <malloc.h>
#include <nand.h>
#include <net.h>
#include <version.h>
#include <watchdog.h>
#include <asm/arch-qca-common/smem.h>
#undef icmp_hdr
#undef ip_hdr

#include "lwip/opt.h"
#include "lwip/tcp.h"
#include "lwip/pbuf.h"
#include "lwip/etharp.h"
#include "lwip/timeouts.h"
#include "lwip/init.h"
#include "lwip/netif.h"
#include "netif/ethernet.h"
#include "be85_web.h"

DECLARE_GLOBAL_DATA_PTR;

#define HDR_MAX		12288		/* browsers add the cookies of whatever else lived at 192.168.0.1 */
#define BODY_MAX	1024		/* requests other than the upload */
#define JSON_MAX	8192
#define LOG_SIZE	65536		/* power of two */
#define IDLE_MS		60000		/* connection without any progress */
#define PAGE		2048
#define SPARE		64
#define CHUNK		16		/* pages read at once for a backup */

struct page { const char *path, *type; const u8 *data; u32 len; };
extern const struct page be85_pages[];		/* pages.c, made by mkpages.py, gzip */

enum { C_HEAD, C_BODY, C_UPLOAD, C_WAIT, C_SEND, C_DUMP };
struct conn {
	struct tcp_pcb *pcb;
	int state;
	char *head;			/* request head, later path and query point into it */
	int head_len;
	char *path, *query;
	int post;
	u32 body_left;
	char body[BODY_MAX + 1];
	int body_len, dead;
	const char *status, *why;	/* refused, but the client only reads the answer after it has sent everything */
	ulong last;
	const u8 *out;			/* answer: data still to be queued */
	u32 out_left;
	u8 *out_mem;
	const u8 *next;			/* second part, static data */
	u32 next_len;
};

enum { S_IDLE, S_RECEIVING, S_CHECKING, S_READY, S_WRITING, S_DONE, S_FAILED };
static const char *const state_name[] = { "idle", "receiving", "checking", "ready", "writing", "done", "failed" };
static struct {
	int state;
	struct conn *c;			/* connection that uploads */
	u32 size, got;
	ulong done, total;		/* flash progress */
	ulong t0;
} up;

enum { A_NONE, A_CHECK, A_FLASH, A_INFO, A_SET, A_WIPE, A_CMD, A_RESTART };
static struct {
	int what, running, stop;
	struct conn *c;			/* waits for the answer */
	char arg[BODY_MAX + 1];
	ulong at;
} act;

static struct {
	struct conn *c;
	loff_t pos, end;
	int raw, have, sent;
	u32 bad;
	u8 *buf;
} dump;

int be85_web_running;
static int in_yield, started, muted;
static struct netif nif;
static ulong activity, link_t, arp_t, led_t, done_t;
static u32 ports_up;
static char json[JSON_MAX];		/* answers built in a network callback */
static char act_json[JSON_MAX];		/* answers of actions: callbacks run while they read the flash */

/* ---------------------------------------------------------------- console log */
static char log_buf[LOG_SIZE];
static u32 log_seq;

int be85_log(const char *s, int n)
{
	if (!(gd->flags & GD_FLG_RELOC))	/* memory is not cleared yet */
		return 0;
	if (muted)
		return 1;
	for (; n--; s++)
		if (*s != '\r')
			log_buf[log_seq++ & (LOG_SIZE - 1)] = *s;
	return 0;
}

/* ---------------------------------------------------------------- lwIP <-> Ethernet driver */
u32_t sys_now(void)
{
	return get_timer(0);
}
static err_t link_output(struct netif *n, struct pbuf *p)
{
	static u8 f[PKTSIZE_ALIGN] __aligned(ARCH_DMA_MINALIGN);

	if (p->tot_len > PKTSIZE)
		return ERR_BUF;
	pbuf_copy_partial(p, f, p->tot_len, 0);
	return eth_send(f, p->tot_len) ? ERR_BUF : ERR_OK;	/* ring full: TCP sends it again */
}
static err_t nif_init(struct netif *n)
{
	n->name[0] = 'e';
	n->name[1] = 't';
	n->output = etharp_output;
	n->linkoutput = link_output;
	n->hwaddr_len = 6;
	memcpy(n->hwaddr, net_ethaddr, 6);
	n->mtu = 1500;
	n->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP | NETIF_FLAG_ETHERNET;
	return ERR_OK;
}
int be85_web_rx(uchar *frame, int len)
{
	struct pbuf *p;

	if (!be85_web_running)
		return 0;
	if (len < 14 || len > PKTSIZE || be85_dhcp_rx(frame, len))
		return 1;
	p = pbuf_alloc(PBUF_RAW, len, PBUF_POOL);
	if (p) {
		pbuf_take(p, frame, len);
		if (nif.input(p, &nif) != ERR_OK)
			pbuf_free(p);
	}
	return 1;
}

/* ---------------------------------------------------------------- connections */
static void conn_free(struct conn *c)
{
	if (up.c == c) {
		up.c = NULL;
		if (up.state == S_RECEIVING) {
			printf("be85: upload interrupted after %u of %u bytes\n", up.got, up.size);
			up.state = S_IDLE;
		}
	}
	if (act.c == c)
		act.c = NULL;
	if (dump.c == c)
		dump.c = NULL;
	free(c->head);
	free(c->out_mem);
	free(c);
}
static void conn_detach(struct conn *c)
{
	tcp_arg(c->pcb, NULL);
	tcp_recv(c->pcb, NULL);
	tcp_sent(c->pcb, NULL);
	tcp_err(c->pcb, NULL);
	tcp_poll(c->pcb, NULL, 0);
}
static void conn_close(struct conn *c)
{
	struct tcp_pcb *p = c->pcb;

	conn_detach(c);
	conn_free(c);
	if (tcp_close(p) != ERR_OK)
		tcp_abort(p);
}
static err_t conn_abort(struct conn *c)
{
	struct tcp_pcb *p = c->pcb;

	conn_detach(c);
	conn_free(c);
	tcp_abort(p);
	return ERR_ABRT;
}
/* queue as much as fits; closes the connection after the last byte.  c is gone when this returns 1 */
static int conn_push(struct conn *c)
{
	u32 n;

	if (c->state != C_SEND)
		return 0;
	while (1) {
		if (!c->out_left && c->next_len) {
			c->out = c->next;
			c->out_left = c->next_len;
			c->next_len = 0;
		}
		if (!c->out_left)
			break;
		n = min_t(u32, c->out_left, min_t(u32, tcp_sndbuf(c->pcb), 8 * TCP_MSS));
		if (!n || tcp_write(c->pcb, c->out, n, TCP_WRITE_FLAG_COPY) != ERR_OK) {
			tcp_output(c->pcb);
			return 0;		/* continues in on_sent() or on_poll() */
		}
		c->out += n;
		c->out_left -= n;
		c->last = get_timer(0);
	}
	tcp_output(c->pcb);
	conn_close(c);
	return 1;
}
/* len < 0: string.  The answer is copied unless it is one of the static pages.
 * "content-length" is in small letters on purpose: the web server of the first uboot2 version (and of the stock U-Boot) takes a
 * line "Content-Length: " inside an uploaded file for a request header, and this program is uploaded there uncompressed. */
static void reply(struct conn *c, const char *status, const char *type, const void *data, int len, const char *more, int is_static)
{
	int n;

	if (len < 0)
		len = strlen(data);
	c->out_mem = malloc(512 + (is_static ? 0 : len));
	if (!c->out_mem) {
		c->dead = 1;			/* on_poll() drops the connection */
		return;
	}
	n = snprintf((char *)c->out_mem, 512, "HTTP/1.1 %s\r\ncontent-type: %s\r\ncontent-length: %d\r\nCache-Control: no-store\r\n"
		     "X-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\nConnection: close\r\n%s\r\n", status, type, len, more ? more : "");
	c->out = c->out_mem;
	c->out_left = n;
	if (is_static) {
		c->next = data;
		c->next_len = len;
	} else {
		memcpy(c->out_mem + n, data, len);
		c->out_left += len;
	}
	c->state = C_SEND;
}
static void reply_json(struct conn *c, const char *s)
{
	reply(c, "200 OK", "application/json", s, -1, NULL, 0);
}
static void reply_error(struct conn *c, const char *status, const char *why)
{
	char s[160];

	snprintf(s, sizeof(s), "{\"ok\":0,\"why\":\"%s\"}", why);
	reply(c, status, "application/json", s, -1, NULL, 0);
}
static void refuse(struct conn *c, const char *status, const char *why)
{
	if (!c->body_left) {
		reply_error(c, status, why);
		return;
	}
	c->status = status;
	c->why = why;
	c->state = C_BODY;
}

/* ---------------------------------------------------------------- requests */
static const char *header(struct conn *c, const char *name)
{
	char *p = c->head;
	int n = strlen(name);

	while ((p = strstr(p, "\r\n")) != NULL) {
		p += 2;
		if (!strncasecmp(p, name, n) && p[n] == ':') {
			for (p += n + 1; *p == ' ' || *p == '\t'; p++)
				;
			return p;
		}
	}
	return NULL;
}
/* a page of another site that was made to resolve to our address has a name there */
static int host_ok(struct conn *c)
{
	const char *h = header(c, "Host");

	if (!h || !strncmp(h, "localhost", 9))
		return 1;
	for (; *h && *h != '\r'; h++)
		if (*h != '.' && *h != ':' && (*h < '0' || *h > '9'))
			return 0;
	return 1;
}
static int hex(char c)
{
	return c >= '0' && c <= '9' ? c - '0' : (c | 32) >= 'a' && (c | 32) <= 'f' ? (c | 32) - 'a' + 10 : -1;
}
/* value of a query parameter, decoded; NULL when it is missing */
static char *param(struct conn *c, const char *name, char *b, int size)
{
	char *p = c->query;
	int n = strlen(name), i = 0;

	while (p && *p) {
		if (!strncmp(p, name, n) && (p[n] == '=' || p[n] == '&' || !p[n])) {
			p += n + (p[n] == '=');
			while (*p && *p != '&' && i < size - 1) {
				if (*p == '%' && hex(p[1]) >= 0 && hex(p[2]) >= 0) {
					b[i++] = hex(p[1]) << 4 | hex(p[2]);
					p += 3;
				} else {
					b[i++] = *p == '+' ? ' ' : *p;
					p++;
				}
			}
			b[i] = 0;
			return b;
		}
		p = strchr(p, '&');
		if (p)
			p++;
	}
	return NULL;
}
static int action(struct conn *c, int what, int wait)
{
	if (act.what != A_NONE || up.state == S_WRITING || up.c || (dump.c && what != A_CHECK)) {
		reply_error(c, "409 Conflict", dump.c ? "backup" : "busy");
		return -1;
	}
	act.what = what;
	act.at = get_timer(0);
	act.stop = 0;
	act.arg[0] = 0;
	act.c = NULL;
	if (wait) {
		act.c = c;
		c->state = C_WAIT;
	}
	return 0;
}
static void get_status(struct conn *c)
{
	int n, i;
	u32 total = up.state == S_WRITING ? up.total : up.size, done = up.state == S_WRITING ? min(up.done, up.total) : up.got;

	n = snprintf(json, JSON_MAX, "{\"state\":\"%s\",\"done\":%u,\"total\":%u,\"busy\":%d,\"uptime\":%lu,\"log\":%u,\"dhcp\":\"%s\",\"ports\":[",
		     state_name[up.state], done, total, act.running, get_timer(0) / 1000, log_seq, be85_dhcp_state());
	for (i = 0; i < 6; i++)
		n += snprintf(json + n, JSON_MAX - n, "%s%d", i ? "," : "", be85_port_speed[i]);
	snprintf(json + n, JSON_MAX - n, "],\"version\":\"%s\"}", version_string);
	reply_json(c, json);
}
static void get_log(struct conn *c)
{
	char b[16], more[32], *s;
	u32 from = param(c, "since", b, sizeof(b)) ? simple_strtoul(b, NULL, 10) : 0, i, n;

	if (from > log_seq || log_seq - from > LOG_SIZE)
		from = log_seq > LOG_SIZE ? log_seq - LOG_SIZE : 0;
	n = log_seq - from;
	s = malloc(n + 1);
	if (!s) {
		reply_error(c, "503 Service Unavailable", "memory");
		return;
	}
	for (i = 0; i < n; i++)
		s[i] = log_buf[(from + i) & (LOG_SIZE - 1)];
	sprintf(more, "X-Seq: %u\r\n", log_seq);
	reply(c, "200 OK", "text/plain; charset=utf-8", s, n, more, 0);
	free(s);
}
static int part_by_index(int i, char *name, u64 *start, u64 *size)
{
	u32 s, n, b = qca_smem_flash_info.flash_block_size;

	if (be85_smem_part(i, name, &s, &n))
		return -1;
	*start = (u64)s * b;
	*size = (u64)n * b;
	return 0;
}
static void get_parts(struct conn *c)
{
	char name[17];
	u64 s, z;
	int i, n = snprintf(json, JSON_MAX, "{\"flash\":%llu,\"page\":%d,\"spare\":%d,\"parts\":[", nand_info[0].size, PAGE, SPARE);

	for (i = 0; !part_by_index(i, name, &s, &z) && n < JSON_MAX - 128; i++)
		n += snprintf(json + n, JSON_MAX - n, "%s{\"name\":\"%s\",\"start\":%llu,\"size\":%llu}", i ? "," : "", name, s, z);
	snprintf(json + n, JSON_MAX - n, "]}");
	reply_json(c, json);
}
static void get_backup(struct conn *c)
{
	struct mtd_info *m = &nand_info[0];
	char want[24], name[17], b[4], *p;
	u64 s = 0, z = m->size;
	int i, r, raw = param(c, "raw", b, sizeof(b)) && b[0] == '1';

	if (!param(c, "part", want, sizeof(want)))
		want[0] = 0;
	if (strcmp(want, "full-flash")) {
		for (i = 0; !(r = part_by_index(i, name, &s, &z)) && strcmp(name, want); i++)
			;
		if (r) {
			reply_error(c, "404 Not Found", "partition");
			return;
		}
	}
	if (m->writesize != PAGE || m->oobsize != SPARE || s + z > m->size) {
		reply_error(c, "500 Internal Server Error", "flash");
		return;
	}
	if (dump.c || act.what != A_NONE || up.state == S_WRITING) {
		reply_error(c, "409 Conflict", "busy");
		return;
	}
	if (!dump.buf)
		dump.buf = memalign(ARCH_DMA_MINALIGN, CHUNK * (PAGE + SPARE));
	c->out_mem = malloc(512);
	if (!dump.buf || !c->out_mem) {
		reply_error(c, "503 Service Unavailable", "memory");
		return;
	}
	for (p = want; *p; p++)
		if (*p == ':')
			*p = '_';
	c->out = c->out_mem;
	c->out_left = snprintf((char *)c->out_mem, 512, "HTTP/1.1 200 OK\r\ncontent-type: application/octet-stream\r\ncontent-length: %llu\r\n"
			       "Content-Disposition: attachment; filename=\"be85-%s%s.bin\"\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n",
			       z / PAGE * (PAGE + (raw ? SPARE : 0)), want, raw ? "-raw" : "");
	c->state = C_DUMP;
	dump.c = c;
	dump.pos = s;
	dump.end = s + z;
	dump.raw = raw;
	dump.have = dump.sent = dump.bad = 0;
	printf("be85: sending %s, %llu MiB%s\n", want, z >> 20, raw ? ", raw" : "");
}
static void get_file(struct conn *c)
{
	const struct page *p;

	for (p = be85_pages; p->path; p++)
		if (!strcmp(p->path, c->path)) {
			reply(c, "200 OK", p->type, p->data, p->len, "Content-Encoding: gzip\r\n", 1);
			return;
		}
	reply_error(c, "404 Not Found", "page");
}
static void do_post(struct conn *c)		/* the body is complete */
{
	const char *p = c->path;

	if (c->why) {
		reply_error(c, c->status, c->why);
	} else if (!strcmp(p, "/api/flash")) {
		if (up.state != S_READY)
			reply_error(c, "409 Conflict", "no package");
		else if (!action(c, A_FLASH, 0)) {
			up.state = S_WRITING;
			up.done = 0;
			up.total = 1;
			reply_json(c, "{\"ok\":1}");
		}
	} else if (!strcmp(p, "/api/info")) {
		action(c, A_INFO, 1);
	} else if (!strcmp(p, "/api/set")) {
		if (!action(c, A_SET, 1))
			strlcpy(act.arg, c->body, sizeof(act.arg));
	} else if (!strcmp(p, "/api/wipe")) {
		action(c, A_WIPE, 1);
	} else if (!strcmp(p, "/api/cmd")) {
		if (!action(c, A_CMD, 0)) {
			strlcpy(act.arg, c->body, sizeof(act.arg));
			reply_json(c, "{\"ok\":1}");
		}
	} else if (!strcmp(p, "/api/stop")) {
		if (act.running && act.what == A_CMD)
			act.stop = 1;
		reply_json(c, "{\"ok\":1}");
	} else if (!strcmp(p, "/api/restart")) {
		if (!action(c, A_RESTART, 0))
			reply_json(c, "{\"ok\":1}");
	} else {
		reply_error(c, "404 Not Found", "page");
	}
}
static void upload_begin(struct conn *c)
{
	if (up.c || act.what != A_NONE || up.state == S_WRITING || up.state == S_DONE) {
		refuse(c, "409 Conflict", "busy");
		return;
	}
	if (!c->body_left || c->body_left > WEB_UPLOAD_MAX) {
		refuse(c, "413 Content Too Large", "size");
		return;
	}
	up.state = S_RECEIVING;
	up.c = c;
	up.size = c->body_left;
	up.got = 0;
	up.t0 = get_timer(0);
	c->state = C_UPLOAD;
	be85_led(0, 0, 1);
	printf("be85: receiving %u bytes\n", up.size);
}
/* the head is complete */
static void request(struct conn *c)
{
	const char *h;
	char *p = c->head, *e;

	activity = get_timer(0);
	tcp_setprio(c->pcb, TCP_PRIO_NORMAL);
	c->post = !strncmp(p, "POST ", 5);
	if (!c->post && strncmp(p, "GET ", 4)) {
		reply_error(c, "405 Method Not Allowed", "method");
		return;
	}
	h = c->post ? header(c, "Content-Length") : NULL;
	c->body_left = h ? simple_strtoul(h, NULL, 10) : 0;
	if (!host_ok(c)) {
		refuse(c, "403 Forbidden", "host");
		return;
	}
	if (c->post && (!(h = header(c, "X-BE85")) || *h != '1')) {
		refuse(c, "403 Forbidden", "header X-BE85 is missing");
		return;
	}
	h = header(c, "Expect");
	if (h && !strncasecmp(h, "100-continue", 12) && c->body_left)
		tcp_write(c->pcb, "HTTP/1.1 100 Continue\r\n\r\n", 25, TCP_WRITE_FLAG_COPY);
	c->path = p + (c->post ? 5 : 4);
	for (e = c->path; *e && *e != ' ' && *e != '\r'; e++)
		if (*e == '?' && !c->query) {
			*e = 0;
			c->query = e + 1;
		}
	*e = 0;
	if (c->post) {
		if (!strcmp(c->path, "/api/upload")) {
			upload_begin(c);
			return;
		}
		c->state = C_BODY;
		if (c->body_left > BODY_MAX)
			refuse(c, "413 Content Too Large", "size");
		if (!c->body_left)
			do_post(c);
	} else if (!strcmp(c->path, "/api/status")) {
		get_status(c);
	} else if (!strcmp(c->path, "/api/log")) {
		get_log(c);
	} else if (!strcmp(c->path, "/api/parts")) {
		get_parts(c);
	} else if (!strcmp(c->path, "/backup")) {
		get_backup(c);
	} else {
		get_file(c);
	}
}
/* data of the request body; more than Content-Length is ignored */
static void body(struct conn *c, const u8 *d, u32 n)
{
	n = min(n, c->body_left);
	c->body_left -= n;
	if (c->state == C_UPLOAD) {
		memcpy((u8 *)WEB_UPLOAD_ADDR + up.got, d, n);
		up.got += n;
		activity = get_timer(0);
		if (!c->body_left) {
			ulong ms = get_timer(up.t0) + 1;

			printf("be85: received %u bytes in %lu ms, %lu KiB/s\n", up.got, ms, up.got / 1024 * 1000 / ms);
			up.c = NULL;
			up.state = S_CHECKING;
			if (action(c, A_CHECK, 1))
				up.state = S_IDLE;
		}
	} else if (c->state == C_BODY) {
		if (!c->why) {
			memcpy(c->body + c->body_len, d, n);
			c->body_len += n;
			c->body[c->body_len] = 0;
		}
		if (!c->body_left)
			do_post(c);
	}
}
static err_t on_recv(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err)
{
	struct conn *c = arg;
	struct pbuf *q;
	char *e;
	u32 n, used;

	if (!c) {
		if (p) {
			tcp_recved(pcb, p->tot_len);
			pbuf_free(p);
		}
		return ERR_OK;
	}
	if (!p) {
		/* the other side has finished sending; a running answer may still go out */
		if (c->state == C_SEND || c->state == C_DUMP || c->state == C_WAIT)
			return ERR_OK;
		return conn_abort(c);
	}
	c->last = get_timer(0);
	for (q = p; q; q = q->next) {
		const u8 *d = q->payload;

		n = q->len;
		if (c->state == C_HEAD) {
			used = min_t(u32, n, HDR_MAX - c->head_len);
			memcpy(c->head + c->head_len, d, used);
			c->head[c->head_len + used] = 0;
			e = strstr(c->head + max(c->head_len - 3, 0), "\r\n\r\n");
			if (!e) {
				if (memchr(c->head + c->head_len, 0, used)) {
					reply_error(c, "400 Bad Request", "head");
					break;
				}
				c->head_len += used;
				if (c->head_len == HDR_MAX) {
					reply_error(c, "431 Request Header Fields Too Large", "head");
					break;
				}
				continue;
			}
			used = e + 4 - (c->head + c->head_len);
			e[2] = 0;		/* keep the last line end for header() */
			d += used;
			n -= used;
			request(c);
		}
		if (n && (c->state == C_UPLOAD || c->state == C_BODY))
			body(c, d, n);
	}
	tcp_recved(pcb, p->tot_len);
	pbuf_free(p);
	conn_push(c);
	return ERR_OK;
}
static err_t on_sent(void *arg, struct tcp_pcb *pcb, u16_t len)
{
	struct conn *c = arg;

	if (c) {
		c->last = get_timer(0);
		conn_push(c);
	}
	return ERR_OK;
}
static void on_err(void *arg, err_t err)		/* the pcb is already gone */
{
	if (arg)
		conn_free(arg);
}
static err_t on_poll(void *arg, struct tcp_pcb *pcb)
{
	struct conn *c = arg;

	if (!c)
		return ERR_OK;
	if (c->dead || (c->state != C_WAIT && get_timer(c->last) > IDLE_MS))
		return conn_abort(c);
	conn_push(c);
	return ERR_OK;
}
static err_t on_accept(void *arg, struct tcp_pcb *pcb, err_t err)
{
	struct conn *c;

	if (err != ERR_OK || !pcb)
		return ERR_VAL;
	c = calloc(1, sizeof(*c));
	if (c)
		c->head = malloc(HDR_MAX + 1);
	if (!c || !c->head) {
		free(c);
		return ERR_MEM;
	}
	c->pcb = pcb;
	c->last = get_timer(0);
	tcp_setprio(pcb, TCP_PRIO_MIN);		/* idle ones make room when all are in use */
	tcp_arg(pcb, c);
	tcp_recv(pcb, on_recv);
	tcp_sent(pcb, on_sent);
	tcp_err(pcb, on_err);
	tcp_poll(pcb, on_poll, 2);
	return ERR_OK;
}

/* ---------------------------------------------------------------- backup, from the main loop */
static void dump_read(void)
{
	struct mtd_info *m = &nand_info[0];
	struct mtd_oob_ops o;
	int unit = PAGE + (dump.raw ? SPARE : 0), i, r;
	size_t n;
	u8 *b;

	dump.have = dump.sent = 0;
	muted = 1;				/* the driver reports every unreadable page */
	in_yield = 1;				/* the connection must not go away in the middle, this takes a few ms */
	n = min_t(u64, CHUNK * PAGE, dump.end - dump.pos);
	if (!dump.raw) {
		i = nand_read(m, dump.pos, &n, dump.buf);
		if (!i || i == -EUCLEAN) {
			dump.pos += n;
			dump.have = n;
		}
	}
	/* spare area wanted, or something in this piece is not readable: page by page */
	for (i = dump.have ? CHUNK : 0; i < CHUNK && dump.pos < dump.end; i++, dump.pos += PAGE) {
		b = dump.buf + i * unit;
		memset(b, 0xff, unit);
		if (dump.raw) {
			memset(&o, 0, sizeof(o));
			o.mode = MTD_OPS_RAW;
			o.len = PAGE;
			o.ooblen = SPARE;
			o.datbuf = b;
			o.oobbuf = b + PAGE;
			r = mtd_read_oob(m, dump.pos, &o);
		} else {
			n = PAGE;
			r = nand_read(m, dump.pos, &n, b);
		}
		if (r < 0 && r != -EUCLEAN) {
			dump.bad++;
			memset(b, 0xff, unit);
		}
		dump.have += unit;
	}
	muted = in_yield = 0;
}
static void dump_poll(void)
{
	struct conn *c = dump.c;
	u32 n;

	if (!c)
		return;
	activity = get_timer(0);
	while (c->out_left) {				/* HTTP head */
		n = min_t(u32, c->out_left, tcp_sndbuf(c->pcb));
		if (!n || tcp_write(c->pcb, c->out, n, TCP_WRITE_FLAG_COPY) != ERR_OK)
			return;
		c->out += n;
		c->out_left -= n;
	}
	if (dump.sent == dump.have) {
		if (dump.pos >= dump.end) {
			printf("be85: sent, %u unreadable pages (filled with 0xff)\n", dump.bad);
			tcp_output(c->pcb);
			conn_close(c);
			return;
		}
		dump_read();
	}
	n = min_t(u32, dump.have - dump.sent, min_t(u32, tcp_sndbuf(c->pcb), 8 * TCP_MSS));
	if (n >= min_t(u32, dump.have - dump.sent, TCP_MSS) && tcp_write(c->pcb, dump.buf + dump.sent, n, TCP_WRITE_FLAG_COPY) == ERR_OK) {
		dump.sent += n;
		c->last = get_timer(0);
	}
	tcp_output(c->pcb);
}

/* ---------------------------------------------------------------- actions, from the main loop */
void be85_progress(ulong done, ulong total)
{
	if (total) {
		up.done = done;
		up.total = total;
	} else if (up.state == S_WRITING) {
		up.done = min(up.done + done, up.total - up.total / 100);	/* 100 % only when everything is finished */
	}
}
static void answer(const char *s)
{
	struct conn *c = act.c;

	act.c = NULL;
	if (c) {
		reply_json(c, s);
		c->last = get_timer(0);
		conn_push(c);
	}
}
static void run_action(void)
{
	char *v;
	int r;

	if (act.what == A_NONE && up.state == S_DONE && get_timer(done_t) > 6000)
		act.what = A_RESTART;			/* the page shows the result until then */
	if (act.what == A_NONE || (act.what == A_RESTART && get_timer(act.at) < 700))
		return;
	act.running = 1;
	switch (act.what) {
	case A_CHECK:
		r = be85_pkg_describe((void *)WEB_UPLOAD_ADDR, up.got, act_json, JSON_MAX);
		up.state = r ? S_IDLE : S_READY;
		answer(act_json);
		break;
	case A_FLASH:
		r = nm_upgradeFirmware((char *)WEB_UPLOAD_ADDR, up.got);
		up.done = up.total;
		up.state = r ? S_FAILED : S_DONE;
		done_t = get_timer(0);
		break;
	case A_INFO:
		be85_info(act_json, JSON_MAX);
		answer(act_json);
		break;
	case A_SET:
		v = strchr(act.arg, '=');
		if (v)
			*v++ = 0;
		r = be85_setting(act.arg, v && *v ? v : NULL);
		answer(r ? "{\"ok\":0,\"why\":\"setting\"}" : "{\"ok\":1}");
		break;
	case A_WIPE:
		r = be85_factory_reset();
		answer(r ? "{\"ok\":0,\"why\":\"flash\"}" : "{\"ok\":1}");
		break;
	case A_CMD:
		printf("%s%s\n", CONFIG_SYS_PROMPT, act.arg);
		run_command(act.arg, 0);
		break;
	case A_RESTART:
		printf("be85: restart\n");
		run_command("reset", 0);
		break;
	}
	act.running = act.stop = 0;
	act.what = A_NONE;
	activity = get_timer(0);
}

/* ---------------------------------------------------------------- main loop */
static void link_poll(void)
{
	struct eth_device *d = eth_get_dev();
	u32 now = 0;
	int i;

	if (get_timer(link_t) >= 1000) {
		link_t = get_timer(0);
		muted = 1;			/* the driver prints a line for every port */
		d->init(d, gd->bd);		/* only touches ports whose state has changed */
		muted = 0;
		for (i = 0; i < 6; i++)
			now |= (be85_port_speed[i] != 0) << i;
		for (i = 0; i < 6; i++)
			if ((now ^ ports_up) >> i & 1)
				printf("be85: port %d %s, %d Mbit/s\n", i + 1, be85_port_speed[i] ? "connected" : "disconnected", be85_port_speed[i]);
		if (now & ~ports_up) {
			arp_t = 0;
			be85_dhcp_start();
		}
		ports_up = now;
	}
	if (ports_up && (!arp_t || get_timer(arp_t) >= 5000)) {
		/* the switch delivers nothing before it has seen a frame from this side, and forgets the address after a while */
		arp_t = get_timer(0);
		etharp_gratuitous(&nif);
	}
}
/* blue: waiting for a file; blinking: no cable */
static void led_poll(void)
{
	if (up.state <= S_READY && get_timer(led_t) >= 100) {
		led_t = get_timer(0);
		be85_led(0, 0, ports_up || (led_t / 400) & 1);
	}
}
void be85_web_yield(void)
{
	if (!be85_web_running || in_yield)
		return;
	in_yield = 1;
	WATCHDOG_RESET();
	eth_rx();
	sys_check_timeouts();
	in_yield = 0;
}
int be85_web_ctrlc(void)
{
	int r;

	if (!be85_web_running || !act.running || in_yield)
		return 0;
	be85_web_yield();
	r = act.stop;
	act.stop = 0;
	return r;
}
static int start(void)
{
	ip4_addr_t ip, mask, gw;
	struct tcp_pcb *p, *l;

	net_init();
	eth_set_current();
	memcpy(net_ethaddr, eth_get_dev()->enetaddr, 6);
	if (started) {				/* started again from the console */
		memcpy(nif.hwaddr, net_ethaddr, 6);
		return 0;
	}
	lwip_init();
	IP4_ADDR(&ip, 192, 168, 0, 1);
	IP4_ADDR(&mask, 255, 255, 255, 0);
	IP4_ADDR(&gw, 0, 0, 0, 0);
	netif_add(&nif, &ip, &mask, &gw, NULL, nif_init, ethernet_input);
	netif_set_default(&nif);
	netif_set_up(&nif);
	netif_set_link_up(&nif);
	p = tcp_new();
	if (!p || tcp_bind(p, IP_ADDR_ANY, 80) != ERR_OK)
		return -1;
	l = tcp_listen(p);
	if (!l)
		return -1;
	tcp_accept(l, on_accept);
	started = 1;
	return 0;
}
int be85_web_run(ulong idle_limit)
{
	int r = 0;

	if (be85_web_running) {
		printf("be85: the recovery page is already running\n");
		return 0;
	}
	activity = get_timer(0);
	if (!eth_get_dev() || start()) {
		printf("be85: no network, the recovery page cannot start\n");
		be85_led(1, 0, 0);
		while (!ctrlc()) {
			WATCHDOG_RESET();
			mdelay(100);
			if (idle_limit && get_timer(activity) >= idle_limit)
				return 1;
		}
		return 0;
	}
	link_t = get_timer(0) - 1000;
	ports_up = 0;
	be85_web_running = 1;
	printf("be85: web server on 192.168.0.1\n");
	while (1) {
		WATCHDOG_RESET();
		eth_rx();
		sys_check_timeouts();
		link_poll();
		be85_dhcp_poll();
		dump_poll();
		run_action();
		led_poll();
		if (ctrlc())
			break;
		if (idle_limit && get_timer(activity) >= idle_limit) {
			r = 1;
			break;
		}
	}
	be85_web_running = 0;
	return r;
}
