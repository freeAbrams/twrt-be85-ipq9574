#!/usr/bin/env python3
"""Run selected functions of an IPQ9574 U-Boot build in a CPU emulator with flash/env calls stubbed.
usage: PYTHONPATH=<unicorn dir> uboot_emutest.py <u-boot ELF> <tool prefix>"""
import sys, struct, subprocess, hashlib
from unicorn import *; from unicorn.arm_const import *
elf, px = sys.argv[1:3]
sym = {}
for l in subprocess.run([px+'nm', elf], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3: sym.setdefault(p[2], int(p[0], 16))
img = subprocess.run([px+'objcopy', '-O', 'binary', elf, '/dev/stdout'], capture_output=True).stdout
BUF = 0x50000000; STACK = 0x4f000000; RET = 0x4e000000; PEB = 0x20000
SLOTS = [(0xf00000, 0x3000000), (0x3f00000, 0x3000000)]
def run(func, args=(), alter=0, stubs=None, env=None, buf=b''):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB); log = []; env = dict(env or {}); heap = [0x4d000000]
    u.mem_map(0x4a400000, 0x200000); u.mem_map(BUF, 0x6000000); u.mem_map(0x4e000000, 0x1100000); u.mem_map(0x4d000000, 0x100000); u.mem_map(0x01000000, 0x200000)
    u.mem_write(0x4a400000, img); u.mem_write(sym['__bss_start'], bytes(sym['__bss_end'] - sym['__bss_start']))
    u.mem_write(BUF, buf)
    u.mem_write(sym['nand_curr_device'], struct.pack('<i', 0)); u.mem_write(sym['nand_info'] + 16, struct.pack('<I', PEB))
    for i, (o, s) in enumerate(SLOTS): u.mem_write(sym['qca_smem_flash_info'] + 0x28 + 16*i, struct.pack('<QQ', o, s))
    u.mem_write(sym['has_boot_alter_flag'], struct.pack('<i', alter))
    u.mem_write(sym['saveenv'], struct.pack('<I', 0x4e000101)); u.mem_write(0x0102d004, struct.pack('<I', 1))
    r = lambda n: u.reg_read(UC_ARM_REG_R0 + n)
    def cstr(a): return bytes(u.mem_read(a, 256)).split(b'\0')[0].decode(errors='replace') if a else None
    def fmt(s, a):
        out = ''; i = 0
        while i < len(s):
            if s[i] == '%':
                j = i + 1
                while s[j] in '0123456789.l-': j += 1
                ll = 'll' in s[i:j]
                if ll and (len(a) and a[0] == 'pad'): a.pop(0)
                c = s[j]; v = a.pop(0) if a else 0
                out += {'s': lambda: cstr(v) or '(null)', 'd': lambda: str(v - (v >> 31 << 32)), 'x': lambda: hex(v)[2:], 'u': lambda: str(v)}.get(c, lambda: '?')(); i = j + 1
            else: out += s[i]; i += 1
        return out
    def s_printf(): 
        sp = u.reg_read(UC_ARM_REG_SP); a = [r(1), r(2), r(3)] + list(struct.unpack('<8I', u.mem_read(sp, 32)))
        f = cstr(r(0)); log.append('PRINT ' + (fmt(f, a) if 'll' not in f else f).strip()); return 0
    def s_erase(): log.append('ERASE off=%#x size=%#x' % (r(0) | r(1) << 32, r(2) | r(3) << 32)); return 0
    def s_write():
        sp = u.reg_read(UC_ARM_REG_SP); ln, mx = struct.unpack('<QQ', u.mem_read(sp, 16))
        log.append('WRITE off=%#x len=%#x max=%#x sha=%s' % (r(2) | r(3) << 32, ln, mx, hashlib.sha256(bytes(u.mem_read(r(0), ln))).hexdigest()[:12])); return 0
    def s_setenv(): log.append('SETENV %s=%s' % (cstr(r(0)), cstr(r(1)))); env[cstr(r(0))] = cstr(r(1)); return 0
    def s_getenv():
        v = env.get(cstr(r(0)))
        if v is None: return 0
        p = heap[0]; heap[0] += len(v) + 4 & ~3; u.mem_write(p, v.encode() + b'\0'); return p
    base = {'printf': s_printf, 'puts': s_printf, 'nm_lib_eraseNandNvram': s_erase, 'nm_lib_writeNandNvram': s_write, 'setenv': s_setenv, 'getenv': s_getenv,
            'check_product_info': lambda: (log.append('CHECK support-list'), 0)[1]}
    def note(n, v=0): return lambda: (log.append('CALL ' + n), v)[1]
    for n, v in (stubs or {}).items(): base[n] = v(u, log, r, cstr) if callable(v) else note(n, v)
    hooks = {sym[n] & ~1: f for n, f in base.items() if n in sym}
    hooks[0x4e000100] = lambda: (log.append('SAVEENV'), 0)[1]
    def code(uc, a, s, d):
        if a in hooks:
            v = hooks[a](); uc.reg_write(UC_ARM_REG_R0, v & 0xffffffff); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif a == RET: uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, code)
    u.reg_write(UC_ARM_REG_SP, STACK + 0xff000); u.reg_write(UC_ARM_REG_LR, RET | 1)
    for i, a in enumerate(args): u.reg_write(UC_ARM_REG_R0 + i, a)
    try: u.emu_start(sym[func] | 1, RET, count=400_000_000); res = r(0); res -= (res >> 31) << 32
    except UcError as e: res = 'EMU ERROR %s pc=%#x' % (e, u.reg_read(UC_ARM_REG_PC))
    if u.reg_read(UC_ARM_REG_PC) & ~1 != RET: res = 'DID NOT RETURN pc=%#x (%s)' % (u.reg_read(UC_ARM_REG_PC), res)
    return res, log
def show(t, x):
    print('==', t); print('   ret =', x[0]); [print('  ', l) for l in x[1]]
import random; random.seed(1)
peb = lambda i: b'UBI#' + bytes([1, 0, 0, 0]) + bytes([i & 255]) * 1000 + b'\xff' * (PEB - 1008)
ubi = b''.join(peb(i) for i in range(12))
def container(root, sig=b'\xff' * 0x80, extra=0):
    sl = b'\0' * 8 + b'SupportList:\n{product_name:BE85}\n'
    tbl = struct.pack('>III', len(root), 1, 0) + b'support-list'.ljust(32, b'\0') + struct.pack('>III', len(root), len(sl), 0)
    body = tbl.ljust(0x800, b'\0') + root + sl; hdr = bytearray(b'fw-type:Deco\n'.ljust(0x1000, b'\xff')); hdr[0x11c:0x19c] = sig
    n = 4 + 16 + 0x1000 + len(body); return struct.pack('>I', n + extra) + b'\x11' * 16 + bytes(hdr) + body
up = lambda b, **k: run('nm_upgradeFirmware', (BUF, len(b)), buf=b, **k)
print('sha of test rootfs', hashlib.sha256(ubi).hexdigest()[:12])
show('raw UBI, running slot 0', up(ubi)); show('raw UBI, running slot 1', up(ubi, alter=1))
show('raw UBI truncated by 100 bytes', up(ubi[:-100])); show('raw UBI with one damaged block', up(ubi[:5*PEB] + b'XXXX' + ubi[5*PEB+4:]))
big = b''.join(peb(i) for i in range(0x3000000 // PEB + 1)); show('raw UBI bigger than the slot', up(big))
show('unsigned TP-Link container', up(container(ubi))); show('unsigned container, truncated', up(container(ubi)[:-5000]))
show('unsigned container, wrong model', up(container(ubi), stubs={'check_product_info': 1})); show('random junk', up(random.randbytes(300000)))
if len(sys.argv) > 3 and sys.argv[3] == 'boot':
    fi = lambda nw, tot: lambda u, log, r, c: lambda: (u.mem_write(r(0), struct.pack('<ii', nw, tot)), log.append('CALL check_fuse'), 0)[2]
    S = {'cli_loop': 0, 'eth_initialize': 0, 'set_led_red': 0, 'do_nand': 0, 'do_fuse_qcn9224': 0}
    for nw, tot in ((0, 4), (3, 4), (1, 4)): show('radio OTP check, %d unfused' % nw, run('board_secure_binary_init', stubs=dict(S, do_check_list_qcn9224_fuse=fi(nw, tot))))
    rc = lambda u, log, r, c: lambda: (log.append('RUN ' + (c(r(0)) or '').strip()), 0)[1]
    B = {'run_command': rc, 'aquantia_phy_reset_init_done': 0, 'qca_scm_call': 0, 'qca807x_phy_reset_init_done': 0, 'is_atf_enabled': 0, 'do_boot_unsignedimg': 0, 'eth_initialize': 0}
    for v in ('3', '1', None): show('bootipq with ubi_expansion=%s' % v, run('do_bootipq', stubs=B, env={} if v is None else {'ubi_expansion': v}))
    show('bootipq, slot 0 fails', run('do_bootipq', stubs=dict(B, do_boot_unsignedimg=1), env={'ubi_expansion': '3', 'bootargs': 'A', 'fsbootargs': 'B'}))
