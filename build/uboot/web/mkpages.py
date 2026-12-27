#!/usr/bin/env python3
"""html/ -> pages.c, compressed; usage: mkpages.py <html dir> <pages.c>"""
import gzip, os, sys
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml'}
src, out = sys.argv[1:3]; c = ['/* made by mkpages.py */\n#include <common.h>\n\nstruct page { const char *path, *type; const u8 *data; u32 len; };\n']; t = []; n = 0
for f in sorted(os.listdir(src)):
    raw = b'\n'.join(l.strip() for l in open(os.path.join(src, f), 'rb').read().splitlines()); d = gzip.compress(raw, 9, mtime=0); i = len(t); n += len(d)
    c.append('static const u8 f%d[] = {\n%s};\n' % (i, ''.join('\t' + ' '.join('%d,' % x for x in d[k:k + 24]) + '\n' for k in range(0, len(d), 24))))
    for p in ['/' + f] + (['/'] if f == 'index.html' else []): t.append('\t{ "%s", "%s", f%d, sizeof(f%d) },\n' % (p, TYPES[os.path.splitext(f)[1]], i, i))
    print(f, len(raw), '->', len(d))
open(out, 'w').write(''.join(c) + 'const struct page be85_pages[] = {\n%s\t{ NULL }\n};\n' % ''.join(t))
