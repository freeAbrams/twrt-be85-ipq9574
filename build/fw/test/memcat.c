/* test helper: memcat <address> <size>, copies physical memory to stdout; the emulator places files above the kernel's memory */
#include <fcntl.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>
int main(int c, char **v)
{
	size_t n = strtoul(v[2], 0, 0), i = 0; ssize_t w;
	char *p = mmap(0, n, PROT_READ, MAP_SHARED, open("/dev/mem", O_RDONLY | O_SYNC), strtoul(v[1], 0, 0));
	static char b[65536];
	if (c < 3 || p == MAP_FAILED) return 1;
	while (i < n) {
		size_t k = n - i < sizeof(b) ? n - i : sizeof(b), j;
		for (j = 0; j < k; j += 8) *(volatile long *)(b + j) = *(volatile long *)(p + i + j);
		if ((w = write(1, b, k)) != (ssize_t)k) return 1;
		i += k;
	}
	return 0;
}
