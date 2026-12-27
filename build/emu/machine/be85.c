/*
 * TP-Link Deco BE85 (IPQ9574) board model, just enough to run the unmodified stock U-Boot (AArch32),
 * a chainloaded U-Boot and the unmodified stock 5.4 kernel (AArch64) from a raw NAND image.
 *
 * Modelled: 4 CPUs, GICv2, UARTDM console, QPIC NAND controller v2.1.1 in serial NAND mode with its BAM DMA,
 * GCC clock handshakes, GPIO inputs (reset / WPS buttons), a mini SBL (MIBIB -> SMEM, APPSBL loader).
 * With -M be85,netdev=<id>: the EDMA rings the U-Boot driver uses and an Aquantia PHY on port 6 (10G), "set_link" pulls the
 * cable.  The switch (PPE) is not modelled, only its habit of delivering nothing before the CPU has sent a frame.
 * Everything else in 0x0-0x3fffffff is plain read-back storage: no PCIe, USB or RPM behaviour, no Ethernet for Linux.
 * TZ services and PSCI come from a small EL3 monitor given with -bios.
 *
 * The NAND file is in chip order: 65536 pages x 2112 bytes (4 codewords of 528), as in be85-full-chip-2112.bin.
 * SPDX-License-Identifier: GPL-2.0-or-later
 */
#include "qemu/osdep.h"
#include "qemu/units.h"
#include "qapi/error.h"
#include "qemu/error-report.h"
#include "qemu/timer.h"
#include "hw/boards.h"
#include "hw/loader.h"
#include "hw/sysbus.h"
#include "hw/qdev-properties.h"
#include "hw/irq.h"
#include "hw/intc/arm_gic.h"
#include "chardev/char-fe.h"
#include "net/net.h"
#include "system/address-spaces.h"
#include "system/system.h"
#include "system/reset.h"
#include "system/runstate.h"
#include "target/arm/cpu.h"
#include "exec/cpu-common.h"

#define TYPE_BE85 MACHINE_TYPE_NAME("be85")
OBJECT_DECLARE_SIMPLE_TYPE(Be85State, BE85)

#define NCPU        4
#define GIC_SPIS    480
#define DRAM_BASE   0x40000000u
#define MON_BASE    0x4a600000u
#define SMEM_BASE   0x4aa00000u
#define UBOOT_BASE  0x4a400000u
#define PERIPH_SIZE 0x40000000u

#define NPAGES      65536
#define PG_DATA     2048
#define PG_RAW      2112
#define CW_RAW      528
#define NBLOCKS     1024

#define NPIPES      8
enum { P_TX, P_RX, P_CMD, P_STS };

typedef struct Pipe {
    uint32_t ctrl, stts, irq_en, evnt, fifo_addr, fifo_size, rd;
    uint32_t off;        /* bytes already moved for the current descriptor */
    uint32_t ce;         /* next command element in the current descriptor */
    GByteArray *q;       /* producer data waiting for descriptors */
} Pipe;

struct Be85State {
    MachineState parent;
    ARMCPU *cpu[NCPU];
    DeviceState *gic;
    MemoryRegion periph, uart_mr, bam_mr, qpic_mr;
    uint32_t *store[PERIPH_SIZE >> 12];
    /* uart */
    CharBackend chr;
    qemu_irq uart_irq;
    uint32_t imr, ncf, snap;
    uint8_t rx; bool rx_full, rx_stale, rx_armed;
    /* bam + qpic */
    qemu_irq bam_irq;
    uint32_t bam_msk, bam_ctrl;
    Pipe pipe[NPIPES];
    uint32_t qr[0x10000 / 4];
    int cw;
    uint8_t feat[256];
    uint8_t *flash;
    /* options */
    char *nand_path, *nand_log_path, *buttons;
    uint32_t button_ms, powercut;
    FILE *nlog;
    uint32_t nops, overprog, ecc_bad;
    int64_t t0;
    uint64_t hot_addr; uint32_t hot_n;
    bool trace;
    /* ethernet */
    char *netdev; NICState *nic; NICConf nc; MemReentrancyGuard guard; MemoryRegion edma_mr;
    uint32_t er[0x100000 / 4], mdio_reg; bool mdio_c45, net_sent;
};

/* ------------------------------------------------------------------ BCH, same code as fw-analysis/scripts/qpic_rawnand.py */
static uint64_t bch_tab[256];
#define BCH_DEG 52
#define BCH_MASK ((1ull << BCH_DEG) - 1)
static void bch_init(void)
{
    enum { M = 13, N = (1 << M) - 1 };
    static uint16_t ex[N], lg[N + 1];
    uint8_t seen[N] = { 0 };
    uint16_t g[BCH_DEG + 2] = { 1 };
    int len = 1, v = 1;
    for (int i = 0; i < N; i++) {
        ex[i] = v; lg[v] = i; v <<= 1;
        if (v >> M) { v ^= 0x201b; }
    }
    for (int i = 1; i < 8; i += 2) {
        for (int c = i; !seen[c]; c = 2 * c % N) {
            seen[c] = 1;
            for (int k = len; k >= 0; k--) {
                uint16_t a = k ? g[k - 1] : 0, b = (k < len && g[k]) ? ex[(lg[g[k]] + c) % N] : 0;
                g[k] = a ^ b;
            }
            len++;
        }
    }
    assert(len == BCH_DEG + 1);
    uint64_t gen = 0;
    for (int k = 0; k < len; k++) { assert(g[k] < 2); gen |= (uint64_t)g[k] << k; }
    for (int b = 0; b < 256; b++) {
        uint64_t r = (uint64_t)b << (BCH_DEG - 8);
        for (int i = 0; i < 8; i++) { r = ((r << 1) ^ ((r >> (BCH_DEG - 1)) & 1 ? gen : 0)) & BCH_MASK; }
        bch_tab[b] = r;
    }
}
static void bch(const uint8_t *d, uint8_t *e)          /* 516 bytes -> 7 */
{
    uint64_t r = 0;
    for (int i = 0; i < 516; i++) { r = ((r << 8) & BCH_MASK) ^ bch_tab[((r >> (BCH_DEG - 8)) ^ d[i]) & 255]; }
    r <<= 4;
    for (int k = 0; k < 7; k++) { e[k] = r >> (48 - 8 * k); }
}

/* ------------------------------------------------------------------ flash array */
static void nand_op(Be85State *s, const char *op, unsigned page, unsigned cw)
{
    if (s->nlog) { fprintf(s->nlog, "%s %u %u\n", op, page, cw); }
    s->nops++;
    if (s->powercut && s->nops == s->powercut) {
        if (s->nlog) { fprintf(s->nlog, "POWERCUT after %u operations\n", s->nops); fclose(s->nlog); }
        msync(s->flash, (size_t)NPAGES * PG_RAW, MS_SYNC);
        fprintf(stderr, "\n[be85] power cut after %u flash operations\n", s->nops);
        _exit(99);
    }
}
static bool all_ff(const uint8_t *p, int n)
{
    while (n--) { if (*p++ != 0xff) { return false; } }
    return true;
}
/* raw 528 -> 527: 516 protected, 7 ecc, 4 spare.  Returns 0 ok, 1 erased, 2 uncorrectable */
static int cw_decode(const uint8_t *raw, uint8_t *out)
{
    uint8_t e[7];
    memcpy(out, raw, 464); memcpy(out + 464, raw + 465, 63);
    if (all_ff(raw, CW_RAW)) { return 1; }
    bch(out, e);
    return memcmp(e, out + 516, 7) ? 2 : 0;
}
static bool nand_read_plain(Be85State *s, unsigned page, uint8_t *out)   /* for the mini SBL */
{
    uint8_t b[527]; bool ok = true;
    for (int c = 0; c < 4; c++) {
        ok &= cw_decode(s->flash + (size_t)page * PG_RAW + c * CW_RAW, b) != 2;
        memcpy(out + c * 516, b, c < 3 ? 516 : 500);
    }
    return ok;
}

/* ------------------------------------------------------------------ BAM */
static uint32_t ld32(hwaddr a) { uint32_t v = 0; address_space_read(&address_space_memory, a, MEMTXATTRS_UNSPECIFIED, &v, 4); return le32_to_cpu(v); }
static void st32(hwaddr a, uint32_t v) { v = cpu_to_le32(v); address_space_write(&address_space_memory, a, MEMTXATTRS_UNSPECIFIED, &v, 4); }

static uint32_t bam_srcs(Be85State *s)
{
    uint32_t v = 0;
    for (int i = 0; i < NPIPES; i++) { if (s->pipe[i].stts & s->pipe[i].irq_en) { v |= 1u << i; } }
    return v;
}
static void bam_update(Be85State *s) { qemu_set_irq(s->bam_irq, (bam_srcs(s) & s->bam_msk & 0x7fffffff) != 0); }

static bool pipe_has(Pipe *p) { return p->fifo_size && p->rd != p->evnt; }
static void pipe_done(Pipe *p, uint32_t flags)
{
    p->rd = (p->rd + 8) % p->fifo_size; p->off = p->ce = 0;
    if (flags & 0x80) { p->stts |= 1; }
    if (flags & 0x40) { p->stts |= 0x20; }
}
static void pipe_drain(Be85State *s, int n)              /* device -> memory */
{
    Pipe *p = &s->pipe[n]; unsigned pos = 0;
    while (pos < p->q->len && pipe_has(p)) {
        uint32_t a = ld32(p->fifo_addr + p->rd), w = ld32(p->fifo_addr + p->rd + 4), len = w & 0xffff;
        uint32_t k = MIN(len - p->off, p->q->len - pos);
        address_space_write(&address_space_memory, a + p->off, MEMTXATTRS_UNSPECIFIED, p->q->data + pos, k);
        pos += k; p->off += k;
        if (p->off == len) { pipe_done(p, w >> 24); }
    }
    if (pos) { g_byte_array_remove_range(p->q, 0, pos); }
}
static void pipe_push(Be85State *s, int n, const uint8_t *d, unsigned len)
{
    g_byte_array_append(s->pipe[n].q, d, len); pipe_drain(s, n);
}
/* memory -> device, one transfer up to and including the EOT descriptor; false when it is not complete yet */
static bool pipe_pull(Be85State *s, uint8_t *buf, unsigned max, unsigned *got)
{
    Pipe *p = &s->pipe[P_TX]; uint32_t rd = p->rd; bool eot = false; unsigned n = 0;
    for (; p->fifo_size && rd != p->evnt && !eot; rd = (rd + 8) % p->fifo_size) { eot = (ld32(p->fifo_addr + rd + 4) >> 24) & 0x40; }
    if (!eot) { return false; }
    for (eot = false; !eot;) {
        uint32_t a = ld32(p->fifo_addr + p->rd), w = ld32(p->fifo_addr + p->rd + 4), len = w & 0xffff, k = MIN(len, max - n);
        address_space_read(&address_space_memory, a, MEMTXATTRS_UNSPECIFIED, buf + n, k);
        n += k; eot = (w >> 24) & 0x40; pipe_done(p, w >> 24);
    }
    *got = n; return true;
}

/* ------------------------------------------------------------------ QPIC */
#define R(o) s->qr[(o) / 4]
static bool nand_locked(Be85State *s) { return s->feat[0xa0] & 0x78; }

static void read_cw(Be85State *s, unsigned page, int cw, int ncw, bool sts)
{
    unsigned col = R(0x04) & 0xffff; bool ecc = !(R(0x28) & 1), last = cw == ncw - 1;
    unsigned base = col + cw * CW_RAW; const uint8_t *pg = s->flash + (size_t)(page % NPAGES) * PG_RAW;
    uint8_t buf[CW_RAW]; int st = 0;
    memset(buf, 0xff, sizeof(buf));
    if (ecc && base + CW_RAW <= PG_RAW) {
        st = cw_decode(pg + base, buf);
    } else if (base < PG_RAW) {
        memcpy(buf, pg + base, MIN(CW_RAW, PG_RAW - base));
        st = all_ff(buf, CW_RAW);
    }
    R(0x14) = 0x20; R(0x18) = 0; R(0xec) = st == 1 ? 0xf0 : 0;
    if (st == 2) {
        R(0x14) |= 0x10; R(0x18) = 0x100; s->ecc_bad++;
        fprintf(stderr, "[be85] uncorrectable codeword: page %u cw %d\n", page, cw);
    }
    for (int i = 0; i < 4; i++) {
        uint32_t loc = R((last ? 0xf40 : 0xf20) + 4 * i), off = loc & 0x3ff, sz = (loc >> 16) & 0x3ff;
        if (sz) { pipe_push(s, P_RX, buf + off, MIN(sz, CW_RAW - off)); }
        if (loc >> 31) { break; }
    }
    if (sts) {
        uint32_t v[3] = { cpu_to_le32(R(0x14)), cpu_to_le32(R(0x18)), cpu_to_le32(R(0xec)) };
        pipe_push(s, P_STS, (uint8_t *)v, 12);
    }
}
static bool prog_cw(Be85State *s, unsigned page, int cw)
{
    uint8_t in[1024], raw[CW_RAW]; unsigned n, base = (R(0x04) & 0xffff) + cw * CW_RAW; bool over = false;
    if (!pipe_pull(s, in, sizeof(in), &n)) { return false; }
    memset(raw, 0xff, sizeof(raw));
    if (!(R(0x28) & 1)) {
        if (n < 516) { memset(in + n, 0xff, 516 - n); }
        memcpy(raw, in, 464); memcpy(raw + 465, in + 464, 52); bch(in, raw + 517);
    } else {
        memcpy(raw, in, MIN(n, CW_RAW));
    }
    R(0x14) = 0x20;
    if (nand_locked(s) || base + CW_RAW > PG_RAW) { R(0x14) |= 0x90; return true; }
    uint8_t *f = s->flash + (size_t)(page % NPAGES) * PG_RAW + base;
    for (int i = 0; i < CW_RAW; i++) { over |= (f[i] & raw[i]) != raw[i]; f[i] &= raw[i]; }
    if (over) { s->overprog++; fprintf(stderr, "[be85] page %u cw %d programmed without erase\n", page, cw); }
    nand_op(s, "P", page, cw);
    return true;
}
static bool qpic_exec(Be85State *s)                       /* false: waiting for write data */
{
    uint32_t cmd = R(0x00), op = cmd & 0xf; int ncw = ((R(0x20) >> 6) & 7) + 1;
    unsigned page = (R(0x04) >> 16) | (R(0x08) & 0xff) << 16;
    switch (op) {
    case 2: case 3: case 4:
        if (cmd & (3 << 22)) {
            int n = cmd & (1 << 22) ? (R(0xf60) & 0xff) + 1 : 1;
            for (int j = 0; j < n; j++) { for (int c = 0; c < ncw; c++) { read_cw(s, page + j, c, ncw, R(0x2c) != 0); } }
        } else {
            read_cw(s, page, s->cw, ncw, false); s->cw = (s->cw + 1) % ncw;
        }
        break;
    case 6: case 7: case 9:
        if (!prog_cw(s, page, s->cw)) { return false; }
        s->cw = (s->cw + 1) % ncw;
        break;
    case 0xa:
        R(0x14) = 0x20;
        if (nand_locked(s) || page >= NPAGES) { R(0x14) |= 0x90; break; }
        memset(s->flash + (size_t)(page & ~63u) * PG_RAW, 0xff, 64 * PG_RAW);
        nand_op(s, "E", page & ~63u, 0);
        break;
    case 0xb: R(0x40) = 0x0021baef; R(0x14) = 0x20; break; /* W25N01GW */
    case 0xe:
        if (cmd >> 31) { s->feat[R(0x04) & 0xff] = R(0xf64); } else { R(0xf64) = s->feat[R(0x04) & 0xff] << 8; }
        R(0x14) = 0x20; break;
    case 1: case 0xd: R(0x14) = 0x20; s->cw = 0; break;
    default: fprintf(stderr, "[be85] qpic op %#x not modelled (cmd %#x)\n", op, cmd); R(0x14) = 0x30;
    }
    return true;
}
static bool qpic_write(Be85State *s, uint32_t off, uint32_t v)
{
    off &= 0xfffc;
    if (off == 0x10) { return !(v & 1) || qpic_exec(s); }
    if (off == 0x04) { s->cw = 0; }
    if (off == 0x4f08) { return true; }
    R(off) = v; return true;
}
static void bam_run(Be85State *s)
{
    Pipe *p = &s->pipe[P_CMD];
    while (pipe_has(p)) {
        uint32_t a = ld32(p->fifo_addr + p->rd), w = ld32(p->fifo_addr + p->rd + 4), len = w & 0xffff;
        for (; p->ce < len / 16; p->ce++) {
            uint32_t ac = ld32(a + 16 * p->ce), d = ld32(a + 16 * p->ce + 4), reg = (ac & 0xffffff) - 0x9b0000;
            if (reg >= 0x10000) { fprintf(stderr, "[be85] command element outside QPIC: %#x\n", ac); continue; }
            if (ac >> 24) { st32(d, R(reg & 0xfffc)); } else if (!qpic_write(s, reg, d)) { bam_update(s); return; }
        }
        pipe_done(p, w >> 24);
    }
    bam_update(s);
}
static uint64_t bam_rd(void *o, hwaddr a, unsigned sz)
{
    Be85State *s = o;
    if (a >= 0x13000 && a < 0x13000 + 0x1000 * NPIPES) {
        Pipe *p = &s->pipe[(a - 0x13000) >> 12];
        switch (a & 0xfff) {
        case 0x000: return p->ctrl;   case 0x010: return p->stts; case 0x018: return p->irq_en; case 0x800: return p->rd;
        case 0x818: return p->evnt;   case 0x81c: return p->fifo_addr; case 0x820: return p->fifo_size;
        }
        return 0;
    }
    switch (a) {
    case 0x0: return s->bam_ctrl;
    case 0x1000: return 0x417;        /* 4 execution environments */
    case 0x1008: return NPIPES;
    case 0x3000: case 0x3010: return bam_srcs(s);
    case 0x3004: case 0x3014: return s->bam_msk;
    case 0x3018: return bam_srcs(s);
    }
    return 0;
}
static void bam_wr(void *o, hwaddr a, uint64_t v, unsigned sz)
{
    Be85State *s = o;
    if (a >= 0x13000 && a < 0x13000 + 0x1000 * NPIPES) {
        int n = (a - 0x13000) >> 12; Pipe *p = &s->pipe[n];
        switch (a & 0xfff) {
        case 0x000: p->ctrl = v; break;
        case 0x004: if (v & 1) { p->rd = p->evnt = p->off = p->ce = p->stts = p->irq_en = p->ctrl = 0; }   /* keep q: Linux resets the status pipe after the command already ran */ break;
        case 0x014: p->stts &= ~v; break;
        case 0x018: p->irq_en = v; break;
        case 0x81c: p->fifo_addr = v; break;
        case 0x820: p->fifo_size = v & 0xffff; break;
        case 0x818: p->evnt = v & 0xffff; if (n == P_RX || n == P_STS) { pipe_drain(s, n); } bam_run(s); break;
        }
    } else if (a == 0) {
        s->bam_ctrl = v & ~1u;
    } else if (a == 0x3004 || a == 0x3014) {
        s->bam_msk = v;
    }
    bam_update(s);
}
static uint64_t qpic_rd(void *o, hwaddr a, unsigned sz) { Be85State *s = o; return R(a & 0xfffc); }
static void qpic_wr(void *o, hwaddr a, uint64_t v, unsigned sz)
{
    if (!qpic_write(o, a, v)) { fprintf(stderr, "[be85] program started by CPU write without data\n"); }
}

/* ------------------------------------------------------------------ UARTDM 1.4 */
static uint32_t uart_isr(Be85State *s) { return 0x81 | (s->rx_stale ? 0x18 : 0); }
static void uart_update(Be85State *s) { qemu_set_irq(s->uart_irq, (uart_isr(s) & s->imr) != 0); }
static int uart_can_rx(void *o) { Be85State *s = o; return !s->rx_full && !s->rx_stale && s->rx_armed; }
static void uart_rx(void *o, const uint8_t *b, int n)
{
    Be85State *s = o;
    s->rx = b[0]; s->rx_full = s->rx_stale = true; s->rx_armed = false; s->snap = 1; uart_update(s);
}
static uint64_t uart_rd(void *o, hwaddr a, unsigned sz)
{
    Be85State *s = o; uint32_t v;
    switch (a) {
    case 0x08: case 0xa4: return 0xc | (s->rx_full ? 1 : 0);
    case 0x10: case 0xac: return uart_isr(s) & s->imr;
    case 0x14: case 0xb4: return uart_isr(s);
    case 0xb0: return s->imr;
    case 0x38: case 0xbc: return s->snap;
    case 0x70 ... 0x7f: case 0x140 ... 0x17f:
        v = s->rx_full ? s->rx : 0; s->rx_full = false; return v;
    }
    return 0;
}
static void uart_wr(void *o, hwaddr a, uint64_t v, unsigned sz)
{
    Be85State *s = o; uint8_t b[4]; unsigned n;
    switch (a) {
    case 0x10: case 0xa8: {
        unsigned c = ((v >> 4) & 0xf) | ((v >> 11) & 1) << 4;
        if (c == 1) { s->rx_full = false; }
        if (c == 8) { s->rx_stale = false; }
        if (((v >> 8) & 7) == 5) { s->rx_armed = true; s->snap = 0; }
        break;
    }
    case 0x14: case 0xb0: s->imr = v; break;
    case 0x40: s->ncf = v; break;
    case 0x70 ... 0x7f: case 0x100 ... 0x13f:
        n = MIN(s->ncf, sz); stl_le_p(b, v); s->ncf -= n;
        qemu_chr_fe_write_all(&s->chr, b, n); break;
    }
    uart_update(s);
    if (uart_can_rx(s)) { qemu_chr_fe_accept_input(&s->chr); }
}

/* ------------------------------------------------------------------ EDMA (ring 0 of each kind) and PHY */
#define E(o) s->er[(o) / 4]
enum { TXD = 0x1000, RXF = 0x29000, RXD = 0x39000, RXD_INT = 0x59000, TXC = 0x79000, TXC_INT = 0x99000 };     /* +0 base, +4 producer, +8 consumer, +c size */
static bool edma_up(Be85State *s) { return s->nic && (E(4) & 3) == 3 && (E(RXD + 0x18) & 1) && (E(RXF + 0x1c) & 1); }
static bool net_up(Be85State *s) { return s->nic && !qemu_get_queue(s->nic)->link_down; }
static void edma_tx(Be85State *s)
{
    uint32_t n = E(TXD + 0xc) & 0xffff, cn = E(TXC + 0xc) & 0xffff;
    while (s->nic && n && cn && (E(TXD + 0x10) & 1) && E(TXD + 8) != E(TXD + 4)) {
        hwaddr d = E(TXD) + 32 * E(TXD + 8), c = E(TXC) + 16 * E(TXC + 4); uint32_t len = ld32(d + 20) & 0x1ffff; uint8_t b[2048];
        if ((E(TXC + 4) + 1) % cn == E(TXC + 8)) { break; }                       /* completion ring full: the hardware waits */
        if (len <= sizeof(b)) {
            address_space_read(&address_space_memory, ld32(d), MEMTXATTRS_UNSPECIFIED, b, len);
            if (len < 60) { memset(b + len, 0, 60 - len); len = 60; }
            if (net_up(s)) { qemu_send_packet(qemu_get_queue(s->nic), b, len); }
            s->net_sent = true;
        }
        st32(c, ld32(d + 8)); st32(c + 4, 0); st32(c + 8, 0); st32(c + 12, 0);
        E(TXD + 8) = (E(TXD + 8) + 1) % n; E(TXC + 4) = (E(TXC + 4) + 1) % cn;
    }
}
static ssize_t edma_rx(NetClientState *nc, const uint8_t *b, size_t len)
{
    Be85State *s = qemu_get_nic_opaque(nc); uint32_t fn = E(RXF + 0xc) & 0xffff, dn = E(RXD + 0xc) & 0xffff;
    if (!edma_up(s) || !s->net_sent || !net_up(s) || len > 2048 || !fn || !dn) { return len; }
    if (E(RXF + 8) == E(RXF + 4) || (E(RXD + 4) + 1) % dn == E(RXD + 8)) { return len; }       /* no buffer: dropped, as on the real chip */
    hwaddr f = E(RXF) + 16 * E(RXF + 8), d = E(RXD) + 32 * E(RXD + 4); uint32_t a = ld32(f);
    address_space_write(&address_space_memory, a, MEMTXATTRS_UNSPECIFIED, b, len);
    st32(d, a); st32(d + 4, 0); st32(d + 8, ld32(f + 8)); st32(d + 12, 0); st32(d + 16, 0x2006); st32(d + 20, len < 60 ? 60 : len); st32(d + 24, 0); st32(d + 28, 0);
    E(RXF + 8) = (E(RXF + 8) + 1) % fn; E(RXD + 4) = (E(RXD + 4) + 1) % dn;
    return len;
}
static NetClientInfo edma_net = { .type = NET_CLIENT_DRIVER_NIC, .size = sizeof(NICState), .receive = edma_rx };
static uint64_t edma_rd(void *o, hwaddr a, unsigned sz)
{
    Be85State *s = o;
    if (a == RXD_INT) { return E(RXD + 4) != E(RXD + 8); }
    if (a == TXC_INT) { return E(TXC + 4) != E(TXC + 8); }
    return a == 0 ? 0x900 : E(a & 0xffffc);
}
static void edma_wr(void *o, hwaddr a, uint64_t v, unsigned sz)
{
    Be85State *s = o;
    if (a == TXD + 8 || a == RXF + 8 || a == RXD + 4 || a == TXC + 4) { return; }              /* indexes of the hardware */
    E(a & 0xffffc) = v;
    if (a == TXD + 4 || a == TXC + 8) { edma_tx(s); }
}
static uint32_t mdio_read(Be85State *s, uint32_t phy_mmd)      /* phy 0 = port 6 with the cable, phy 8 = port 5 without */
{
    unsigned phy = phy_mmd >> 8, mmd = phy_mmd & 0x1f;
    if (s->nic && s->mdio_c45 && (phy == 0 || phy == 8)) {
        switch (mmd << 16 | s->mdio_reg) {
        case 0x10002: return 0x31c3;
        case 0x10003: return 0x1c12;                           /* AQR113C B0 */
        case 0x70001: return phy == 0 && net_up(s) ? 0x2c : 0x28;
        case 0x7c800: return 3 << 1 | 1;                       /* 10G, full duplex */
        }
    }
    return 0x1080;                                             /* "calibration done", otherwise U-Boot waits forever */
}

/* ------------------------------------------------------------------ everything else */
static bool is_rcg_cmd(uint32_t a)
{
    static const uint32_t gcc[] = { 0x2004,0x2018,0x202c,0x3004,0x3018,0x302c,0x4004,0x4018,0x402c,0x5004,0x5018,0x502c,0x6004,0x6018,
        0x602c,0x7004,0x7018,0x702c,0x17004,0x17088,0x17090,0x1c004,0x24004,0x2400c,0x25004,0x25028,0x25030,0x25078,0x27004,0x2700c,
        0x28004,0x28018,0x28020,0x28028,0x29018,0x29020,0x29028,0x2a018,0x2a020,0x2a028,0x2b018,0x2b020,0x2b028,0x2c004,0x2c018,0x2c02c,
        0x2d004,0x2d00c,0x2d014,0x2d01c,0x2e004,0x31004,0x32004,0x33004,0x33018,0x8004,0x9004,0xa004 };
    static const uint32_t nss[] = { 0x16008,0x28104,0x28110,0x2811c,0x28128,0x28134,0x28140,0x2814c,0x28158,0x28164,0x28170,0x2817c,0x28188,
        0x28194,0x28204,0x28304,0x28404,0x28604,0x28704,0x2870c,0x28714,0x2871c,0x28724,0x2872c,0x287b4,0xe008 };
    if (a >> 19 == 0x1800000 >> 19) { for (int i = 0; i < ARRAY_SIZE(gcc); i++) { if (a - 0x1800000 == gcc[i]) { return true; } } }
    if (a >> 19 == 0x39b00000 >> 19) { for (int i = 0; i < ARRAY_SIZE(nss); i++) { if (a - 0x39b00000 == nss[i]) { return true; } } }
    return false;
}
static bool is_pll_mode(uint32_t a)
{
    return a == 0x1820000 || a == 0x1821000 || a == 0x1822000 || a == 0x39b28000 || a == 0xb116000;
}
static bool button_down(Be85State *s, int gpio)
{
    const char *n = gpio == 45 ? "reset" : gpio == 43 ? "wps" : NULL;
    return n && s->buttons && strstr(s->buttons, n) &&
           qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) - s->t0 < s->button_ms;
}
static uint64_t per_rd(void *o, hwaddr a, unsigned sz)
{
    Be85State *s = o; uint32_t w = a & ~3u, v = s->store[w >> 12] ? s->store[w >> 12][(w & 0xfff) / 4] : 0;
    uint64_t t;
    if (w == 0x4a2000 || w == 0x4a2004) {
        t = muldiv64(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), 24000000, NANOSECONDS_PER_SECOND);
        return w & 4 ? t >> 32 : (uint32_t)t;
    }
    if (w >= 0x1000000 && w < 0x1041000 && (w & 0xfff) == 4) {
        int g = (w - 0x1000000) >> 12; uint32_t cfg = s->store[w >> 12] ? s->store[w >> 12][0] : 0;
        bool in = cfg & (1 << 9) ? (v >> 1) & 1 : !button_down(s, g);
        return (v & ~1u) | in;
    }
    if (w == 0x9004c) { return mdio_read(s, s->store[0x90] ? s->store[0x90][0x44 / 4] : 0); }
    if ((w & ~0x30000u) == 0x7a001e0) { return 0x1080; }   /* SerDes calibration done */
    if (w == 0xe3004) { return 1; }                        /* PRNG: data available */
    if (w == 0xe3000) { return g_random_int(); }
    if (is_rcg_cmd(w)) { v &= ~1u; }
    if (is_pll_mode(w)) { v |= 0xc0000000; }
    if (s->trace && a == s->hot_addr) {
        if (++s->hot_n == 20000) { fprintf(stderr, "[be85] polling %#" HWADDR_PRIx " (reads %#x) pc=%#" PRIx64 "\n", a, v, (uint64_t)(is_a64(&s->cpu[0]->env) ? s->cpu[0]->env.pc : s->cpu[0]->env.regs[15])); }
    } else { s->hot_addr = a; s->hot_n = 0; }
    return v >> (8 * (a & 3));
}
static void per_wr(void *o, hwaddr a, uint64_t v, unsigned sz)
{
    Be85State *s = o; uint32_t w = a & ~3u, sh = 8 * (a & 3), m = sz == 4 ? ~0u : ((1u << (8 * sz)) - 1) << sh;
    if (!s->store[w >> 12]) { s->store[w >> 12] = g_malloc0(4096); }
    uint32_t *p = &s->store[w >> 12][(w & 0xfff) / 4];
    *p = (*p & ~m) | (((uint32_t)v << sh) & m);
    if (w == 0x90050) { s->mdio_c45 = s->store[0x90][0x40 / 4] & 0x100; if (s->mdio_c45 && !(v & 3)) { s->mdio_reg = s->store[0x90][0x48 / 4] & 0xffff; } }
    if (w == 0x4ab004 && v == 0xff1) { qemu_system_shutdown_request(SHUTDOWN_CAUSE_GUEST_SHUTDOWN); }
    if (w == 0x4ab000 && !(v & 1)) { qemu_system_reset_request(SHUTDOWN_CAUSE_GUEST_RESET); }
}
#define OPS(n, r, w, max) static const MemoryRegionOps n = { .read = r, .write = w, .endianness = DEVICE_LITTLE_ENDIAN, \
    .valid = { .min_access_size = 1, .max_access_size = 8, .unaligned = true }, .impl = { .min_access_size = 1, .max_access_size = max } }
OPS(per_ops, per_rd, per_wr, 4);
OPS(uart_ops, uart_rd, uart_wr, 4);
OPS(bam_ops, bam_rd, bam_wr, 4);
OPS(qpic_ops, qpic_rd, qpic_wr, 4);
OPS(edma_ops, edma_rd, edma_wr, 4);

/* ------------------------------------------------------------------ mini SBL */
static void smem_item(uint8_t *part, unsigned *pos, int id, const void *d, unsigned len)
{
    unsigned sz = ROUND_UP(len, 8); uint8_t *e = part + *pos;
    stw_le_p(e, 0xa5a5); stw_le_p(e + 2, id); stl_le_p(e + 4, sz); stw_le_p(e + 8, sz - len); stw_le_p(e + 10, 0); stl_le_p(e + 12, 0);
    memcpy(e + 16, d, len); *pos += 16 + sz;
}
static void mini_sbl(Be85State *s)
{
    uint8_t *ram = memory_region_get_ram_ptr(MACHINE(s)->ram), *sm = ram + (SMEM_BASE - DRAM_BASE), pg[PG_DATA + 16], pt[16 + 32 * 28];
    const uint32_t csz = 0x20000, coff = 0x10000; unsigned pos = 32, app = 0, appsz = 0; uint8_t *c = sm + coff;
    memset(sm, 0, 0x100000);
    /* partition table: second page of MIBIB */
    if (!nand_read_plain(s, 0x180800 / PG_DATA, pg) || ldl_le_p(pg) != 0x55ee73aa) { error_report("be85: no MIBIB partition table in NAND"); exit(1); }
    memcpy(pt, pg, sizeof(pt));
    unsigned n = ldl_le_p(pt + 12);
    for (unsigned i = 0; i < n; i++) {
        uint8_t *e = pt + 16 + 28 * i; stl_le_p(e + 24, 0);        /* attr: main NAND */
        if (!strncmp((char *)e, "0:APPSBL", 16)) { app = ldl_le_p(e + 16) * 64; appsz = ldl_le_p(e + 20) * 64; }
    }
    struct { int id; uint32_t v; } it[] = { {498, 11}, {499, 0}, {500, 0}, {501, 0x20000}, {502, 0x8000000}, {504, 0} };
    uint32_t mach[2] = { cpu_to_le32(1), cpu_to_le32(0x8050301) }, si[25] = { cpu_to_le32(3), cpu_to_le32(513), cpu_to_le32(0x10001) };
    uint8_t ramt[24 + 32 * 72] = { 0 };
    stl_le_p(ramt, 0x9da5e0a8); stl_le_p(ramt + 4, 0xaf9ec4e2); stl_le_p(ramt + 8, 2); stl_le_p(ramt + 16, 1);
    stq_le_p(ramt + 24 + 16, DRAM_BASE); stq_le_p(ramt + 24 + 24, MACHINE(s)->ram_size);
    stl_le_p(ramt + 24 + 36, 14); stl_le_p(ramt + 24 + 44, 1); stq_le_p(ramt + 24 + 64, MACHINE(s)->ram_size);
    memcpy(c, "$PRT", 4); stw_le_p(c + 4, 0xfffe); stw_le_p(c + 6, 0xfffe); stl_le_p(c + 8, csz); stl_le_p(c + 16, csz);
    smem_item(c, &pos, 9, pt, sizeof(pt));
    smem_item(c, &pos, 137, si, sizeof(si));
    smem_item(c, &pos, 402, ramt, sizeof(ramt));
    smem_item(c, &pos, 425, mach, sizeof(mach));
    for (int i = 0; i < ARRAY_SIZE(it); i++) { uint32_t v = cpu_to_le32(it[i].v); smem_item(c, &pos, it[i].id, &v, 4); }
    stl_le_p(c + 12, pos);
    stl_le_p(sm + 64 + 7 * 4, 12 << 16); stl_le_p(sm + 192, 1); stl_le_p(sm + 196, 0x3000); stl_le_p(sm + 200, 0xd000);   /* legacy header, SBL version 12 */
    uint8_t *t = sm + 0xff000;
    memcpy(t, "$TOC", 4); stl_le_p(t + 4, 1); stl_le_p(t + 8, 1);
    stl_le_p(t + 32, coff); stl_le_p(t + 36, csz); stw_le_p(t + 44, 0xfffe); stw_le_p(t + 46, 0xfffe);
    /* APPSBL ELF */
    g_autofree uint8_t *img = g_malloc(appsz * PG_DATA + 64);
    for (unsigned i = 0; i < appsz; i++) {
        if (!nand_read_plain(s, app + i, pg)) { error_report("be85: APPSBL page %u has an ECC error", i); }
        memcpy(img + i * PG_DATA, pg, PG_DATA);
    }
    if (memcmp(img, "\x7f" "ELF\x01", 5)) { fprintf(stderr, "[be85] APPSBL is not an ELF image, the board is bricked\n"); exit(97); }
    unsigned ph = ldl_le_p(img + 28), np = lduw_le_p(img + 44); bool found = false;
    for (unsigned i = 0; i < np; i++, ph += 32) {
        if (ldl_le_p(img + ph) == 1) {
            uint32_t off = ldl_le_p(img + ph + 4), pa = ldl_le_p(img + ph + 12), fs = ldl_le_p(img + ph + 16);
            if (off + fs <= appsz * PG_DATA && pa >= DRAM_BASE) { memcpy(ram + (pa - DRAM_BASE), img + off, fs); found = true; }
        }
    }
    if (!found) { fprintf(stderr, "[be85] APPSBL has no usable LOAD segment\n"); exit(97); }
}
static void be85_reset(void *o)
{
    Be85State *s = o; uint8_t *ram = memory_region_get_ram_ptr(MACHINE(s)->ram);
    for (int i = 0; i < PERIPH_SIZE >> 12; i++) { g_free(s->store[i]); s->store[i] = NULL; }
    memset(s->qr, 0, sizeof(s->qr)); R(0x4f08) = 0x20010001; memset(s->feat, 0, 256); s->feat[0xa0] = 0x7c; s->feat[0xb0] = 0x18;
    for (int i = 0; i < NPIPES; i++) { GByteArray *q = s->pipe[i].q; memset(&s->pipe[i], 0, sizeof(Pipe)); s->pipe[i].q = q; g_byte_array_set_size(q, 0); }
    s->bam_msk = s->bam_ctrl = s->imr = s->ncf = 0; s->rx_full = s->rx_stale = s->rx_armed = false; s->cw = 0;
    memset(s->er, 0, sizeof(s->er)); s->net_sent = false;
    s->t0 = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL);
    /* DRAM content does not survive a power cycle: fill the area the loaders use with junk */
    memset(ram, 0xa5, 0x10000000);
    if (load_image_size(MACHINE(s)->firmware, ram + (MON_BASE - DRAM_BASE), 0x100000) <= 0) { error_report("be85: cannot load the EL3 monitor (-bios)"); exit(1); }
    mini_sbl(s);
    if (s->nlog) { fprintf(s->nlog, "RESET\n"); }
    for (int i = 0; i < NCPU; i++) { cpu_reset(CPU(s->cpu[i])); }
}

/* ------------------------------------------------------------------ machine */
static void be85_init(MachineState *m)
{
    Be85State *s = BE85(m); MemoryRegion *sys = get_system_memory(); int fd;
    if (!s->nand_path || !m->firmware) { error_report("be85: need -M be85,nand=<chip image> and -bios <EL3 monitor>"); exit(1); }
    fd = open(s->nand_path, O_RDWR);
    if (fd < 0 || lseek(fd, 0, SEEK_END) != (off_t)NPAGES * PG_RAW) { error_report("be85: %s is not a %u byte chip image", s->nand_path, NPAGES * PG_RAW); exit(1); }
    s->flash = mmap(NULL, (size_t)NPAGES * PG_RAW, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (s->flash == MAP_FAILED) { error_report("be85: mmap failed"); exit(1); }
    if (s->nand_log_path) { s->nlog = fopen(s->nand_log_path, "w"); if (s->nlog) { setvbuf(s->nlog, NULL, _IOLBF, 0); } }
    bch_init();
    for (int i = 0; i < NPIPES; i++) { s->pipe[i].q = g_byte_array_new(); }
    memory_region_add_subregion(sys, DRAM_BASE, m->ram);
    memory_region_init_io(&s->periph, OBJECT(m), &per_ops, s, "be85.periph", PERIPH_SIZE);
    memory_region_add_subregion_overlap(sys, 0, &s->periph, -10);
    memory_region_init_io(&s->uart_mr, OBJECT(m), &uart_ops, s, "be85.uart", 0x200);
    memory_region_add_subregion(sys, 0x78b1000, &s->uart_mr);
    memory_region_init_io(&s->bam_mr, OBJECT(m), &bam_ops, s, "be85.bam", 0x1c000);
    memory_region_add_subregion(sys, 0x7984000, &s->bam_mr);
    memory_region_init_io(&s->qpic_mr, OBJECT(m), &qpic_ops, s, "be85.qpic", 0x10000);
    memory_region_add_subregion(sys, 0x79b0000, &s->qpic_mr);
    if (s->netdev) {
        NetClientState *peer = qemu_find_netdev(s->netdev);
        if (!peer) { error_report("be85: no -netdev with id %s", s->netdev); exit(1); }
        s->nc.peers.ncs[0] = peer; s->nc.peers.queues = 1; qemu_macaddr_default_if_unset(&s->nc.macaddr);
        s->nic = qemu_new_nic(&edma_net, &s->nc, "be85-edma", "nic0", &s->guard, s);
        memory_region_init_io(&s->edma_mr, OBJECT(m), &edma_ops, s, "be85.edma", 0x100000);
        memory_region_add_subregion(sys, 0x3ab00000, &s->edma_mr);
    }
    for (int i = 0; i < NCPU; i++) {
        Object *c = object_new(m->cpu_type); s->cpu[i] = ARM_CPU(c);
        object_property_set_int(c, "cntfrq", 24000000, &error_fatal);
        object_property_set_int(c, "rvbar", MON_BASE, &error_fatal);
        object_property_set_bool(c, "has_el2", false, &error_fatal);
        qdev_realize(DEVICE(c), NULL, &error_fatal);
    }
    s->gic = qdev_new(TYPE_ARM_GIC);
    qdev_prop_set_uint32(s->gic, "revision", 2); qdev_prop_set_uint32(s->gic, "num-cpu", NCPU);
    qdev_prop_set_uint32(s->gic, "num-irq", GIC_SPIS + 32); qdev_prop_set_bit(s->gic, "has-security-extensions", false);
    sysbus_realize_and_unref(SYS_BUS_DEVICE(s->gic), &error_fatal);
    sysbus_mmio_map(SYS_BUS_DEVICE(s->gic), 0, 0xb000000); sysbus_mmio_map(SYS_BUS_DEVICE(s->gic), 1, 0xb002000);
    for (int i = 0; i < NCPU; i++) {
        DeviceState *c = DEVICE(s->cpu[i]); int ppi = GIC_SPIS + i * 32 + 16;
        qdev_connect_gpio_out(c, GTIMER_PHYS, qdev_get_gpio_in(s->gic, ppi + 3)); qdev_connect_gpio_out(c, GTIMER_VIRT, qdev_get_gpio_in(s->gic, ppi + 4));
        qdev_connect_gpio_out(c, GTIMER_HYP, qdev_get_gpio_in(s->gic, ppi + 1)); qdev_connect_gpio_out(c, GTIMER_SEC, qdev_get_gpio_in(s->gic, ppi + 2));
        sysbus_connect_irq(SYS_BUS_DEVICE(s->gic), i, qdev_get_gpio_in(c, ARM_CPU_IRQ));
        sysbus_connect_irq(SYS_BUS_DEVICE(s->gic), i + NCPU, qdev_get_gpio_in(c, ARM_CPU_FIQ));
    }
    s->uart_irq = qdev_get_gpio_in(s->gic, 0x132); s->bam_irq = qdev_get_gpio_in(s->gic, 0x92);
    if (serial_hd(0)) {
        qemu_chr_fe_init(&s->chr, serial_hd(0), &error_abort);
        qemu_chr_fe_set_handlers(&s->chr, uart_can_rx, uart_rx, NULL, NULL, s, NULL, true);
    }
    qemu_register_reset(be85_reset, s);
}
#define STRPROP(name, field) \
    static char *get_##field(Object *o, Error **e) { return g_strdup(BE85(o)->field); } \
    static void set_##field(Object *o, const char *v, Error **e) { g_free(BE85(o)->field); BE85(o)->field = g_strdup(v); }
STRPROP("nand", nand_path)
STRPROP("nand-log", nand_log_path)
STRPROP("buttons", buttons)
STRPROP("netdev", netdev)
static bool get_trace(Object *o, Error **e) { return BE85(o)->trace; }
static void set_trace(Object *o, bool v, Error **e) { BE85(o)->trace = v; }
static void be85_instance_init(Object *o)
{
    Be85State *s = BE85(o); s->button_ms = 30000;
    object_property_add_uint32_ptr(o, "button-ms", &s->button_ms, OBJ_PROP_FLAG_READWRITE);
    object_property_add_uint32_ptr(o, "powercut", &s->powercut, OBJ_PROP_FLAG_READWRITE);
}
static void be85_class_init(ObjectClass *oc, const void *d)
{
    MachineClass *mc = MACHINE_CLASS(oc);
    mc->desc = "TP-Link Deco BE85 (IPQ9574), boot chain model"; mc->init = be85_init;
    mc->max_cpus = mc->min_cpus = mc->default_cpus = NCPU; mc->default_ram_size = 1 * GiB; mc->default_ram_id = "be85.ram";
    mc->default_cpu_type = ARM_CPU_TYPE_NAME("cortex-a72"); mc->no_parallel = mc->no_floppy = mc->no_cdrom = true;
    object_class_property_add_str(oc, "nand", get_nand_path, set_nand_path);
    object_class_property_set_description(oc, "nand", "raw chip image, 65536 pages x 2112 bytes, modified in place");
    object_class_property_add_str(oc, "nand-log", get_nand_log_path, set_nand_log_path);
    object_class_property_add_str(oc, "buttons", get_buttons, set_buttons);
    object_class_property_add_str(oc, "netdev", get_netdev, set_netdev);
    object_class_property_add_bool(oc, "trace", get_trace, set_trace);
}
static const TypeInfo be85_type = { .name = TYPE_BE85, .parent = TYPE_MACHINE, .instance_size = sizeof(Be85State),
    .instance_init = be85_instance_init, .class_init = be85_class_init };
static void be85_register(void) { type_register_static(&be85_type); }
type_init(be85_register)
