"""Damaged and wrong packages that must be refused."""
import subprocess, os, sys; from pack import *
g = open('out/fw-B.itb', 'rb').read(); w = lambda n, b: open('out/bad-%s.itb' % n, 'wb').write(b)
w('truncated', g[:len(g) - 100000]); i = g.find(b'hsqs') + 500000; w('bitflip', g[:i] + bytes([g[i] ^ 1]) + g[i + 1:])
w('junk', os.urandom(3000000)); w('stockslot', open('out/slot-A.ubi', 'rb').read())
subprocess.run('rm -rf /tmp/sqgz.$$; mkdir -p out/tmpd; echo hi > out/tmpd/x; mksquashfs out/tmpd out/gz.sqfs -comp gzip -noappend -quiet -no-progress >/dev/null', shell=True)
package('out/bad-gzip.itb', 'out/linux.itb', 'out/gz.sqfs'); package('out/bad-notlinux.itb', 'out/root-B.sqfs', 'out/root-B.sqfs')
s = subprocess.run
import pack
c = pack.COMPAT; pack.COMPAT = 'tplink,archer-be800'; package('out/bad-otherboard.itb', 'out/linux.itb', 'out/root-B.sqfs'); pack.COMPAT = c
o = pack.node; pack.node = lambda n, p, pr, h=('sha256',): o(n, p, pr, ('crc32',) if h == ('sha256',) else h); package('out/bad-nosha256.itb', 'out/linux.itb', 'out/root-B.sqfs'); pack.node = o
# correct checksums, wrong content: root file system cut short, kernel FIT without the configuration of this board
q = open('out/root-B.sqfs', 'rb').read(); w('short.tmp', q[:len(q) - 200000]); package('out/bad-shortroot.itb', 'out/linux.itb', 'out/bad-short.tmp.itb'); os.unlink('out/bad-short.tmp.itb')
c = pack.confs; pack.confs = lambda d, names=(): c(d, ('config@other',)); pack.linux('in/stock-kernel.lzma', 'in/be85_2_0_0.dtb', 'out/other.itb'); pack.confs = c; package('out/bad-otherconfig.itb', 'out/other.itb', 'out/root-B.sqfs')
