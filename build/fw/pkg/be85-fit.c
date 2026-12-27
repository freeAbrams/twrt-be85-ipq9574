/*
 * be85-fit: check a BE85 update package (FIT made by build/boot2/pack.py) and take images out of it.
 *   be85-fit check <file>               verify board, structure and every sha256; exit code 0 = good
 *   be85-fit extract <file> <image>     write the data of /images/<image> to stdout
 *   be85-fit size <file> <image>        print its length, exit code 1 if there is no such image
 * Everything the second stage boot loader refuses (flash_package() in be85_boot2.c) is refused here too.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define COMPAT "tplink,deco-be85-v2"
#define CONFIG "/configurations/config@BE85_2_0_0"

static uint8_t *f;
static size_t len;
static uint32_t o_struct, o_str, sz_struct, sz_str;

static uint32_t be(const void *p) { const uint8_t *b = p; return (uint32_t)b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3]; }

/* ---- sha256 */
static const uint32_t K[64] = {
0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2 };
#define R(x, n) ((x) >> (n) | (x) << (32 - (n)))
static void block(uint32_t *h, const uint8_t *p)
{
	uint32_t w[64], v[8], a, b;
	int i;

	for (i = 0; i < 16; i++) w[i] = be(p + 4 * i);
	for (; i < 64; i++)
		w[i] = w[i - 16] + (R(w[i - 15], 7) ^ R(w[i - 15], 18) ^ w[i - 15] >> 3) + w[i - 7] + (R(w[i - 2], 17) ^ R(w[i - 2], 19) ^ w[i - 2] >> 10);
	memcpy(v, h, 32);
	for (i = 0; i < 64; i++) {
		a = v[7] + (R(v[4], 6) ^ R(v[4], 11) ^ R(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
		b = (R(v[0], 2) ^ R(v[0], 13) ^ R(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
		memmove(v + 1, v, 28); v[4] += a; v[0] = a + b;
	}
	for (i = 0; i < 8; i++) h[i] += v[i];
}
static void sha256(const uint8_t *p, size_t n, uint8_t *out)
{
	uint32_t h[8] = { 0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19 };
	uint8_t t[128] = { 0 };
	size_t i, r = n % 64, m = r < 56 ? 64 : 128;

	for (i = 0; i + 64 <= n; i += 64) block(h, p + i);
	memcpy(t, p + i, r); t[r] = 0x80;
	for (i = 0; i < 8; i++) t[m - 1 - i] = (uint64_t)n * 8 >> (8 * i);
	for (i = 0; i < m; i += 64) block(h, t + i);
	for (i = 0; i < 32; i++) out[i] = h[i / 4] >> (24 - 8 * (i % 4));
}

/* ---- flattened device tree: property <prop> of node <path>, e.g. "/images/linux" */
static const uint8_t *prop(const char *path, const char *name, uint32_t *n)
{
	char cur[256] = "";
	uint32_t p = o_struct, end = o_struct + sz_struct, tag, l, s;
	size_t k;
	int depth = 0;

	while (p + 4 <= end) {
		tag = be(f + p); p += 4;
		if (tag == 1) {
			const char *nn = (char *)f + p;

			k = strnlen(nn, end - p);
			if (p + k >= end || strlen(cur) + k + 2 > sizeof(cur)) return NULL;
			if (depth++) { strcat(cur, "/"); strcat(cur, nn); }
			p += (k + 4) & ~3u;
		} else if (tag == 2) {
			if (--depth > 0) *strrchr(cur, '/') = 0;
			if (depth <= 0) return NULL;
		} else if (tag == 3) {
			if (p + 8 > end) return NULL;
			l = be(f + p); s = be(f + p + 4); p += 8;
			if (l > end - p || s >= sz_str) return NULL;
			if (!strcmp(cur, path) && !strncmp((char *)f + o_str + s, name, sz_str - s)) { *n = l; return f + p; }
			p += (l + 3) & ~3u;
		} else if (tag != 4) return NULL;
	}
	return NULL;
}
static int header(void)
{
	if (len < 64 || be(f) != 0xd00dfeed || be(f + 4) > len) return -1;
	o_struct = be(f + 8); o_str = be(f + 12); sz_str = be(f + 32); sz_struct = be(f + 36);
	return o_struct > len || sz_struct > len - o_struct || o_str > len || sz_str > len - o_str || !sz_str ? -1 : 0;
}
static int load(const char *name)
{
	FILE *fp = fopen(name, "rb");
	long n;

	if (!fp || fseek(fp, 0, SEEK_END) || (n = ftell(fp)) < 64 || n > 64 << 20) return -1;
	rewind(fp);
	if (!(f = calloc(1, n + 4)) || fread(f, 1, n, fp) != (size_t)n) return -1;
	fclose(fp); len = n;
	return header();
}
/* linux and uboot2 are FIT images themselves and must have the configuration that the boot loaders ask for */
static int inner_ok(const uint8_t *d, uint32_t n)
{
	uint8_t *f0 = f;
	size_t len0 = len;
	uint32_t l;
	int r;

	f = (uint8_t *)d; len = n;
	r = !header() && prop(CONFIG, "kernel", &l) && prop(CONFIG, "fdt", &l);
	f = f0; len = len0; header();
	return r;
}
static int squashfs_ok(const uint8_t *d, uint32_t n)
{
	uint64_t used = 0;
	int i;

	if (n < 96 || memcmp(d, "hsqs", 4) || d[20] != 4 || d[21]) return 0;	/* 4 = xz */
	for (i = 7; i >= 0; i--) used = used << 8 | d[40 + i];
	return used <= n;
}
static int image_ok(const char *img, int needed)
{
	char p[64], h[80];
	const uint8_t *d, *a, *v;
	uint8_t sum[32];
	uint32_t n, na, nv;
	int i;

	snprintf(p, sizeof(p), "/images/%s", img);
	if (!(d = prop(p, "data", &n)) || !n) {
		if (needed) fprintf(stderr, "no \"%s\" image in the package\n", img);
		return needed ? -1 : 0;
	}
	for (i = 1; i < 5; i++) {
		snprintf(h, sizeof(h), "%s/hash@%d", p, i);
		if (!(a = prop(h, "algo", &na)) || na != 7 || memcmp(a, "sha256", 7) || !(v = prop(h, "value", &nv)) || nv != 32) continue;
		sha256(d, n, sum);
		if (memcmp(sum, v, 32)) { fprintf(stderr, "%s: checksum error\n", img); return -1; }
		if (!strcmp(img, "rootfs") && !squashfs_ok(d, n)) { fprintf(stderr, "rootfs is not a complete squashfs with xz\n"); return -1; }
		if (strcmp(img, "rootfs") && !inner_ok(d, n)) { fprintf(stderr, "%s is not a FIT image for this board\n", img); return -1; }
		return 0;
	}
	fprintf(stderr, "%s: no sha256\n", img);
	return -1;
}
int main(int c, char **v)
{
	const uint8_t *d;
	char p[64];
	uint32_t n;

	if (c < 3) { fprintf(stderr, "usage: be85-fit check <file> | extract <file> <image> | size <file> <image>\n"); return 2; }
	if (load(v[2])) { fprintf(stderr, "not a BE85 update package, or damaged\n"); return 1; }
	if (!strcmp(v[1], "check")) {
		if (!(d = prop("", "compatible", &n)) || n != sizeof(COMPAT) || memcmp(d, COMPAT, n)) { fprintf(stderr, "package is not for " COMPAT "\n"); return 1; }
		return image_ok("linux", 1) || image_ok("rootfs", 1) || image_ok("uboot2", 0) ? 1 : 0;
	}
	if (c < 4) return 2;
	snprintf(p, sizeof(p), "/images/%s", v[3]);
	if (!(d = prop(p, "data", &n))) return 1;
	if (!strcmp(v[1], "size")) return printf("%u\n", n) < 0;
	return fwrite(d, 1, n, stdout) != n || fflush(stdout) ? 1 : 0;
}
