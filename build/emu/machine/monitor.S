/* Minimal EL3 "TZ": starts U-Boot in AArch32 SVC and serves SMCs.
 * Known calls: IS_CALL_AVAIL -> 1, EL1 switch to AArch64; everything else returns 0 with result 0.
 * PSCI: VERSION, CPU_ON, AFFINITY_INFO, CPU_SUSPEND (as WFI), SYSTEM_RESET, SYSTEM_OFF. */
	.section .text
	.globl _start
_start:	b	reset
	.balign 0x800
vec:	.rept 4
	b	bad
	.balign 0x80
	.endr
	.rept 4
	b	bad
	.balign 0x80
	.endr
	.rept 2			/* lower EL AArch64 sync, then AArch32 sync below */
	b	smc
	.balign 0x80
	b	bad
	.balign 0x80
	b	bad
	.balign 0x80
	b	bad
	.balign 0x80
	.endr
reset:	adr	x0, vec
	msr	vbar_el3, x0
	msr	cptr_el3, xzr
	mrs	x0, cntfrq_el0
	ldr	x0, =24000000
	msr	cntfrq_el0, x0
	mrs	x0, mpidr_el1
	ands	x0, x0, #3
	b.ne	second
	mov	x0, #0x531		/* NS, RES1, HCE off, lower EL AArch32 */
	bic	x0, x0, #0x400
	bic	x0, x0, #0x100
	msr	scr_el3, x0
	isb
	mov	x0, #0x1d3		/* AArch32 SVC, A/I/F masked, ARM state */
	msr	spsr_el3, x0
	ldr	x0, =0x4a400000
	msr	elr_el3, x0
	mov	x0, xzr
	mov	x1, xzr
	mov	x2, xzr
	eret
/* every SMC is recorded in a ring at 0x4a610000: count, then 16-byte entries (w0-w3) */
smc:	msr	tpidr_el3, x9
	mov	sp, x10
	ldr	x9, =0x4a610000
	ldr	w10, [x9]
	add	w10, w10, #1
	str	w10, [x9]
	and	w10, w10, #0xff
	add	x9, x9, x10, lsl #4
	stp	w0, w1, [x9]
	stp	w2, w3, [x9, #8]
	mov	x10, sp
	mrs	x9, esr_el3
	lsr	x9, x9, #26
	cmp	x9, #0x13
	b.eq	1f
	cmp	x9, #0x17
	b.ne	bad
1:	mov	w10, #0xbf000000	/* PSCI is owner 4, SMC32 or SMC64 */
	and	w9, w0, w10
	mov	w10, #0x84000000
	cmp	w9, w10
	b.eq	psci
	mov	x10, sp
	and	w9, w0, #0xffff		/* service << 8 | command */
	cmp	w9, #0x601
	b.eq	avail
	cmp	w9, #0x10f
	b.eq	sw64
	mov	x0, xzr
	mov	x1, xzr
	mov	x2, xzr
	mov	x3, xzr
	mrs	x9, tpidr_el3
	eret
avail:	mov	x0, xzr
	mov	x1, #1
	mrs	x9, tpidr_el3
	eret
sw64:	mov	w9, w2			/* kernel_params: 9 x u64 regs, then kernel_start */
	ldr	x10, [x9, #72]
	ldp	x0, x1, [x9]
	ldp	x2, x3, [x9, #16]
to64:	msr	elr_el3, x10
	mrs	x9, scr_el3
	orr	x9, x9, #0x400		/* RW: EL1 is AArch64 */
	msr	scr_el3, x9
	mov	x9, #0x3c5		/* EL1h, DAIF masked */
	msr	spsr_el3, x9
	ldr	x9, =0x30d00800
	msr	sctlr_el1, x9
	tlbi	vmalle1
	dsb	sy
	isb
	eret
/* secondary CPUs wait here for CPU_ON; mailbox: 0x4a611000 + 32 * cpu = { entry, context } */
second:	ldr	x9, =0x4a611000
	add	x9, x9, x0, lsl #5
	str	xzr, [x9]
	dsb	sy
3:	wfe
	ldr	x10, [x9]
	cbz	x10, 3b
	ldr	x0, [x9, #8]
	mov	x1, xzr
	mov	x2, xzr
	mov	x3, xzr
	b	to64
psci:	and	w9, w0, #0x1f
	cbz	w9, 4f
	cmp	w9, #1
	b.eq	5f
	cmp	w9, #3
	b.eq	6f
	cmp	w9, #4
	b.eq	7f
	cmp	w9, #8
	b.eq	8f
	cmp	w9, #9
	b.eq	9f
	mov	x0, #-1
	b	10f
4:	mov	w0, #0x10000		/* version 1.0 */
	b	10f
5:	wfi
	mov	x0, xzr
	b	10f
6:	and	x9, x1, #3		/* CPU_ON(cpu, entry, context) */
	ldr	x10, =0x4a611000
	add	x9, x10, x9, lsl #5
	ldr	x10, [x9]
	cbnz	x10, 11f
	str	x3, [x9, #8]
	dsb	sy
	str	x2, [x9]
	dsb	sy
	sev
	mov	x0, xzr
	b	10f
11:	mov	x0, #-4			/* already on */
	b	10f
7:	and	x9, x1, #3		/* AFFINITY_INFO: 0 on, 1 off */
	cbz	x9, 12f
	ldr	x10, =0x4a611000
	add	x9, x10, x9, lsl #5
	ldr	x10, [x9]
	cbnz	x10, 12f
	mov	x0, #1
	b	10f
12:	mov	x0, xzr
10:	mov	x10, sp
	mrs	x9, tpidr_el3
	eret
8:	mov	w10, #0x0ff1		/* power off: model-only register */
	ldr	x9, =0x4ab004
	str	w10, [x9]
	b	.
9:	ldr	x9, =0x4ab000		/* PS_HOLD */
	str	wzr, [x9]
	b	.
bad:	mrs	x0, esr_el3
	mrs	x1, elr_el3
	mrs	x2, far_el3
2:	wfe
	b	2b
