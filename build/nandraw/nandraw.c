/* Read-only raw NAND reader (page data without ECC correction + OOB) for the BE85.
 * usage: nandraw <mtd index> <first page> <page count|0=all> <pause ms per block>
 * Output on stdout: 2048 raw data bytes + 64 OOB bytes per page. The device is opened O_RDONLY,
 * so the kernel rejects every erase/write ioctl on this descriptor. Only MEMGETINFO,
 * MTDFILEMODE and MEMREADOOB64 are issued. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include <mtd/mtd-user.h>
static int put(const unsigned char *p, size_t n) {
	while (n) { ssize_t r = write(1, p, n); if (r < 0) { if (errno == EINTR) continue; return -1; } p += r; n -= r; }
	return 0;
}
int main(int argc, char **argv) {
	if (argc != 5) { fprintf(stderr, "usage: nandraw mtd first count pause_ms\n"); return 2; }
	char dev[32]; snprintf(dev, sizeof dev, "/dev/mtd%dro", atoi(argv[1]));
	long first = atol(argv[2]), count = atol(argv[3]), pause = atol(argv[4]);
	int fd = open(dev, O_RDONLY | O_CLOEXEC);
	if (fd < 0) { snprintf(dev, sizeof dev, "/dev/mtd%d", atoi(argv[1])); fd = open(dev, O_RDONLY | O_CLOEXEC); }
	if (fd < 0) { perror(dev); return 1; }
	struct mtd_info_user mi;
	if (ioctl(fd, MEMGETINFO, &mi)) { perror("MEMGETINFO"); return 1; }
	if (mi.writesize != 2048 || mi.oobsize != 64 || mi.erasesize != 131072) { fprintf(stderr, "unexpected geometry\n"); return 1; }
	if (ioctl(fd, MTDFILEMODE, (void *)MTD_FILE_MODE_RAW)) { perror("MTDFILEMODE"); return 1; }
	long total = mi.size / 2048, errs = 0;
	if (!count || first + count > total) count = total - first;
	unsigned char pg[2112];
	for (long i = first; i < first + count; i++) {
		struct mtd_oob_buf64 ob = { .start = (unsigned long long)i * 2048, .length = 64, .usr_ptr = (unsigned long)(pg + 2048) };
		memset(pg, 0xEE, sizeof pg);
		if (pread(fd, pg, 2048, (off_t)i * 2048) != 2048) { fprintf(stderr, "%s page %ld data: %s\n", dev, i, strerror(errno)); errs++; }
		if (ioctl(fd, MEMREADOOB64, &ob)) { fprintf(stderr, "%s page %ld oob: %s\n", dev, i, strerror(errno)); errs++; }
		if (errs > 8) { fprintf(stderr, "too many errors, stopping\n"); return 1; }
		if (put(pg, sizeof pg)) { fprintf(stderr, "output closed\n"); return 1; }
		if (pause && (i & 63) == 63) { struct timespec t = { pause / 1000, (pause % 1000) * 1000000L }; nanosleep(&t, 0); }
	}
	fprintf(stderr, "%s pages %ld errors %ld\n", dev, count, errs);
	return errs != 0;
}
