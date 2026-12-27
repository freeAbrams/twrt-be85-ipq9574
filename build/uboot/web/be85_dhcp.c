/*
 * BE85 recovery web page: small DHCP server, so that a computer needs no manual address.
 * Message handling after net/dhcpd.c of github.com/1980490718/u-boot-2016 (C) 2026 Willem Lee, GPL-2.0+.
 *
 * The unit may still be connected to the home network.  It must not hand out addresses there, so the server first asks for
 * an address itself and stays silent as long as another DHCP server answers.  It never announces a router or a DNS server.
 *
 * SPDX-License-Identifier:	GPL-2.0+
 */
#include <common.h>
#include <net.h>
#include "be85_web.h"

#define LEASES		32
#define FIRST_IP	0xc0a80064	/* 192.168.0.100 */
#define SERVER_IP	0xc0a80001	/* 192.168.0.1 */
#define LEASE_TIME	3600		/* s; the computer asks again anyway when the unit restarts, its link goes down then */
#define PROBE_TIME	5500		/* ms; dnsmasq (OpenWrt routers) first pings an address for 3 s before it offers it */
#define PROBE_VALID	15000		/* ms, a request later than this is a reason to look again */

enum { DISCOVER = 1, OFFER, REQUEST, DECLINE, ACK, NAK };

struct __packed dhcp_frame {
	u8 dst[6], src[6];
	__be16 type;
	u8 vhl, tos;
	__be16 len, id, frag;
	u8 ttl, proto;
	__be16 sum;
	__be32 sip, dip;
	__be16 sport, dport, ulen, usum;
	u8 op, htype, hlen, hops;
	__be32 xid;
	__be16 secs, flags;
	__be32 ciaddr, yiaddr, siaddr, giaddr;
	u8 chaddr[16], sname[64], file[128];
	u8 cookie[4];
	u8 opt[312 - 4];
};
#define FIXED	offsetof(struct dhcp_frame, opt)

static const u8 magic[4] = { 99, 130, 83, 99 };
static u8 lease[LEASES][6];
static int lease_next;
static int probing, probes;		/* looking for another server */
static ulong probe_t, probe_end;
static u32 foreign, probe_xid;

static u16 csum(const void *p, int n, u32 s)
{
	const u8 *b = p;

	for (; n > 1; n -= 2, b += 2)
		s += b[0] << 8 | b[1];
	if (n)
		s += b[0] << 8;
	while (s >> 16)
		s = (s & 0xffff) + (s >> 16);
	return s;
}
static u8 *option(struct dhcp_frame *f, int len, int code, int want)
{
	u8 *p = f->opt, *e = (u8 *)f + len;

	while (p < e && *p != 255) {
		if (!*p) {
			p++;
			continue;
		}
		if (p + 2 > e || p + 2 + p[1] > e)
			break;
		if (p[0] == code)
			return p[1] == want ? p + 2 : NULL;
		p += 2 + p[1];
	}
	return NULL;
}
static u8 *add(u8 *p, int code, u32 v, int n)
{
	int i;

	*p++ = code;
	*p++ = n;
	for (i = n - 1; i >= 0; i--)
		*p++ = v >> (8 * i);
	return p;
}
static void send(struct dhcp_frame *f, u8 *end, u32 sip, int sport, int dport)
{
	int n = max_t(int, end - (u8 *)f, offsetof(struct dhcp_frame, op) + 300);	/* BOOTP minimum */
	int ip = n - 14, udp = ip - 20;

	memset(f->dst, 0xff, 6);
	memcpy(f->src, net_ethaddr, 6);
	f->type = htons(0x0800);
	f->vhl = 0x45;
	f->len = htons(ip);
	f->ttl = 64;
	f->proto = 17;
	f->sip = htonl(sip);
	f->dip = 0xffffffff;
	f->sum = htons(~csum(&f->vhl, 20, 0));
	f->sport = htons(sport);
	f->dport = htons(dport);
	f->ulen = htons(udp);
	f->usum = htons(~csum(&f->sip, 8 + udp, 17 + udp) ? : 0xffff);
	eth_send(f, n);
}
static void probe(void)
{
	static struct dhcp_frame f __aligned(8);
	u8 *p = f.opt;

	memset(&f, 0, sizeof(f));
	f.op = 1;
	f.htype = 1;
	f.hlen = 6;
	f.xid = probe_xid;
	f.flags = htons(0x8000);
	memcpy(f.chaddr, net_ethaddr, 6);
	memcpy(f.cookie, magic, 4);
	p = add(p, 53, DISCOVER, 1);
	*p++ = 255;
	send(&f, p, 0, 68, 67);
}
static void look(void)
{
	probing = 1;
	probes = 0;
	probe_t = get_timer(0);
	probe_xid = 0xbe850000 ^ (u32)get_ticks();
}
void be85_dhcp_start(void)
{
	foreign = 0;
	look();
}
void be85_dhcp_poll(void)
{
	if (!probing)
		return;
	if (probes < 3 && get_timer(probe_t) >= probes * 1500) {
		probes++;
		probe();
	}
	if (get_timer(probe_t) >= PROBE_TIME) {
		probing = 0;
		probe_end = get_timer(0);
		if (!foreign)
			printf("be85: no other DHCP server, computers get an address from this unit\n");
	}
}
const char *be85_dhcp_state(void)
{
	static char s[32];

	if (foreign) {
		sprintf(s, "%d.%d.%d.%d", foreign >> 24, foreign >> 16 & 255, foreign >> 8 & 255, foreign & 255);
		return s;
	}
	return probing ? "probing" : "on";
}
static u32 address_for(const u8 *mac)
{
	int i;

	for (i = 0; i < LEASES; i++)
		if (!memcmp(lease[i], mac, 6))
			return FIRST_IP + i;
	i = lease_next;
	lease_next = (lease_next + 1) % LEASES;
	memcpy(lease[i], mac, 6);
	return FIRST_IP + i;
}
static void answer(const struct dhcp_frame *q, int type, u32 ip)
{
	static struct dhcp_frame f __aligned(8);
	u8 *p = f.opt;

	memset(&f, 0, sizeof(f));
	f.op = 2;
	f.htype = 1;
	f.hlen = 6;
	f.xid = q->xid;
	f.flags = htons(0x8000);
	f.yiaddr = htonl(ip);
	memcpy(f.chaddr, q->chaddr, 16);
	memcpy(f.cookie, magic, 4);
	p = add(p, 53, type, 1);
	p = add(p, 54, SERVER_IP, 4);
	if (type != NAK) {
		p = add(p, 1, 0xffffff00, 4);
		p = add(p, 51, LEASE_TIME, 4);
	}
	*p++ = 255;
	send(&f, p, SERVER_IP, 67, 68);
}
int be85_dhcp_rx(const u8 *frame, int len)
{
	struct dhcp_frame *f = (struct dhcp_frame *)frame;
	u8 *t, *o;
	u32 ip, want;
	int i;

	if (len < (int)FIXED || f->type != htons(0x0800) || f->vhl != 0x45 || f->proto != 17 || (f->frag & htons(0x3fff)) ||
	    (f->dport != htons(67) && f->dport != htons(68)))
		return 0;
	if (ntohs(f->len) + 14 < len)
		len = ntohs(f->len) + 14;
	if (len < (int)FIXED || memcmp(f->cookie, magic, 4) || f->htype != 1 || f->hlen != 6)
		return 1;
	t = option(f, len, 53, 1);
	if (!t)
		return 1;
	if (f->op == 2) {
		o = option(f, len, 54, 4);
		ip = o ? o[0] << 24 | o[1] << 16 | o[2] << 8 | o[3] : ntohl(f->sip);
		if ((*t == OFFER || *t == ACK) && ip != SERVER_IP && ip && ip != foreign) {
			foreign = ip;
			printf("be85: DHCP server %s found on the network, this unit gives out no addresses\n", be85_dhcp_state());
		}
		return 1;
	}
	if (f->op != 1 || (*t != DISCOVER && *t != REQUEST) || !memcmp(f->chaddr, net_ethaddr, 6) || foreign)
		return 1;
	for (i = 0; i < LEASES && memcmp(lease[i], f->chaddr, 6); i++)
		;
	if (*t == DISCOVER || i == LEASES) {		/* renewals of our own clients are answered at once */
		if (probing)
			return 1;			/* the client asks again after a few seconds */
		if (get_timer(probe_end) > PROBE_VALID) {
			look();
			return 1;
		}
	}
	ip = address_for(f->chaddr);
	if (*t == DISCOVER) {
		answer(f, OFFER, ip);
	} else {
		o = option(f, len, 54, 4);
		if (o && (o[0] << 24 | o[1] << 16 | o[2] << 8 | o[3]) != SERVER_IP)
			return 1;			/* it chose another server */
		o = option(f, len, 50, 4);
		want = o ? o[0] << 24 | o[1] << 16 | o[2] << 8 | o[3] : ntohl(f->ciaddr);
		if (want == ip)
			printf("be85: address 192.168.0.%d given to %pM\n", ip & 255, f->chaddr);
		answer(f, want == ip ? ACK : NAK, ip);
	}
	probe_end = get_timer(0);			/* conversation in progress, no need to look again */
	return 1;
}
