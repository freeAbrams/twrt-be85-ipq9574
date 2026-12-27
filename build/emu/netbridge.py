#!/usr/bin/env python3
"""Runs inside a container: tap0 <-> the network card of the emulated unit (unix datagram sockets, one frame each).
usage: netbridge.py <dir with net.a/net.b> [loss in percent]"""
import fcntl, os, random, select, socket, struct, sys, time
d, loss = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0
t = os.open('/dev/net/tun', os.O_RDWR); fcntl.ioctl(t, 0x400454ca, struct.pack('16sH22x', b'tap0', 0x1002))
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); b = d + '/net.b'
if os.path.exists(b): os.unlink(b)
s.bind(b); os.chmod(b, 0o777); s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
print('ready', flush=True)
while True:
    for f in select.select([t, s], [], [])[0]:
        if f is s:
            x = s.recv(4096)
            if random.random() * 100 >= loss:
                try: os.write(t, x)
                except OSError: pass            # tap0 is down
        else:
            x = os.read(t, 4096)
            if random.random() * 100 < loss: continue
            for _ in range(200):                # wait for the emulator instead of dropping
                try: s.sendto(x, socket.MSG_DONTWAIT, d + '/net.a'); break
                except BlockingIOError: time.sleep(0.001)
                except OSError: break           # emulator not running
