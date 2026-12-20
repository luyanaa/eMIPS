	.file	1 "ctint.c"

 # -G value = 0, Cpu = 6000, ISA = 2
 # GNU C version 2.8.1 (mips-sgi-irix5.3) compiled by CC.
 # options passed:  -mfp32 -mgp32 -mno-abicalls -mips2 -mgas -O2
 # -fverbose-asm -fno-builtin -fno-common -fPIC -fgnu-linker
 # options enabled:  -fdefer-pop -fomit-frame-pointer -fcse-follow-jumps
 # -fcse-skip-blocks -fexpensive-optimizations -fthread-jumps
 # -fstrength-reduce -fpeephole -fforce-mem -ffunction-cse -finline
 # -fkeep-static-consts -fcaller-saves -fpcc-struct-return -fdelayed-branch
 # -frerun-cse-after-loop -fschedule-insns -fschedule-insns2 -fPIC
 # -fsjlj-exceptions -fverbose-asm -fgnu-linker -mgas -meb -mcpu=6000
 # -mips2

gcc2_compiled.:
__gnu_compiled_c:
	.rdata
	.align	2
$LC0:

	.byte	0x54,0x61,0x67,0x0
	.align	2
$LC1:

	.byte	0x49,0x72,0x71,0x53,0x74,0x61,0x74,0x75
	.byte	0x73,0x0
	.align	2
$LC2:

	.byte	0x49,0x72,0x71,0x52,0x61,0x77,0x53,0x74
	.byte	0x61,0x74,0x75,0x73,0x0
	.align	2
$LC3:

	.byte	0x49,0x72,0x71,0x45,0x6e,0x61,0x62,0x6c
	.byte	0x65,0x0
	.align	2
$LC4:

	.byte	0x49,0x72,0x71,0x45,0x6e,0x61,0x62,0x6c
	.byte	0x65,0x43,0x6c,0x65,0x61,0x72,0x0
	.text
	.align	2
	.globl	DumpAicRegisters
	.ent	DumpAicRegisters
DumpAicRegisters:
	.frame	$sp,24,$31		# vars= 0, regs= 2/0, args= 16, extra= 0
	.mask	0x80010000,-4
	.fmask	0x00000000,0
	subu	$sp,$sp,24
	la	$4,$LC0
	sw	$31,20($sp)
	.set	noreorder
	.set	nomacro
	jal	Puts
	sw	$16,16($sp)
	.set	macro
	.set	reorder

	li	$16,-393216			# 0xfffa0000
	#.set	volatile
	lw	$4,0($16)
	#.set	novolatile
	jal	PutWord
	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,10			# 0x0000000a
	.set	macro
	.set	reorder

	la	$4,$LC1
	jal	Puts
	#.set	volatile
	lw	$4,4($16)
	#.set	novolatile
	jal	PutWord
	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,10			# 0x0000000a
	.set	macro
	.set	reorder

	la	$4,$LC2
	jal	Puts
	#.set	volatile
	lw	$4,8($16)
	#.set	novolatile
	jal	PutWord
	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,10			# 0x0000000a
	.set	macro
	.set	reorder

	la	$4,$LC3
	jal	Puts
	#.set	volatile
	lw	$4,12($16)
	#.set	novolatile
	jal	PutWord
	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,10			# 0x0000000a
	.set	macro
	.set	reorder

	la	$4,$LC4
	jal	Puts
	#.set	volatile
	lw	$4,16($16)
	#.set	novolatile
	jal	PutWord
	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,10			# 0x0000000a
	.set	macro
	.set	reorder

	lw	$31,20($sp)
	lw	$16,16($sp)
	#nop
	.set	noreorder
	.set	nomacro
	j	$31
	addu	$sp,$sp,24
	.set	macro
	.set	reorder

	.end	DumpAicRegisters
	.rdata
	.align	2
$LC5:

	.byte	0x48,0x69,0x4d,0x6f,0x6d,0x21,0x20,0x73
	.byte	0x70,0x3d,0x0
	.align	2
$LC6:

	.byte	0x45,0x6e,0x61,0x62,0x6c,0x69,0x6e,0x67
	.byte	0x20,0x69,0x6e,0x74,0x65,0x72,0x72,0x75
	.byte	0x70,0x74,0x73,0x20,0x66,0x6f,0x72,0x20
	.byte	0x55,0x53,0x41,0x52,0x54,0x2e,0x2e,0x2e
	.byte	0x0
	.align	2
$LC7:

	.byte	0x44,0x6f,0x6e,0x65,0xa,0x0
	.align	2
$LC8:

	.byte	0x44,0x69,0x73,0x61,0x62,0x6c,0x69,0x6e
	.byte	0x67,0x20,0x69,0x6e,0x74,0x65,0x72,0x72
	.byte	0x75,0x70,0x74,0x73,0x20,0x66,0x6f,0x72
	.byte	0x20,0x55,0x53,0x41,0x52,0x54,0x2e,0x2e
	.byte	0x2e,0x0
	.text
	.align	2
	.globl	main
	.ent	main
main:
	.frame	$sp,40,$31		# vars= 0, regs= 5/0, args= 16, extra= 0
	.mask	0x800f0000,-8
	.fmask	0x00000000,0
	subu	$sp,$sp,40
	sw	$16,16($sp)
	move	$16,$4
	li	$4,63			# 0x0000003f
	sw	$31,32($sp)
	sw	$19,28($sp)
	sw	$18,24($sp)
	.set	noreorder
	.set	nomacro
	jal	PutChar
	sw	$17,20($sp)
	.set	macro
	.set	reorder

	.set	noreorder
	.set	nomacro
	jal	GetChar
	li	$19,-393216			# 0xfffa0000
	.set	macro
	.set	reorder

	la	$4,$LC5
	jal	Puts
	.set	noreorder
	.set	nomacro
	jal	PutWord
	move	$4,$16
	.set	macro
	.set	reorder

	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,10			# 0x0000000a
	.set	macro
	.set	reorder

	#.set	volatile
	lw	$3,0($19)
	#.set	novolatile
	li	$2,5			# 0x00000005
	.set	noreorder
	.set	nomacro
	bne	$3,$2,$L4
	li	$16,98			# 0x00000062
	.set	macro
	.set	reorder

	.set	noreorder
	.set	nomacro
	jal	DumpAicRegisters
	li	$18,-458752			# 0xfff90000
	.set	macro
	.set	reorder

	la	$4,$LC6
	.set	noreorder
	.set	nomacro
	jal	Puts
	li	$17,3			# 0x00000003
	.set	macro
	.set	reorder

	li	$4,65536			# 0x00010000
	li	$2,2			# 0x00000002
	#.set	volatile
	sw	$17,8($18)
	#.set	novolatile
	#.set	volatile
	sw	$2,12($19)
	#.set	novolatile
	jal	Delay
	la	$16,$LC7
	.set	noreorder
	.set	nomacro
	jal	Puts
	move	$4,$16
	.set	macro
	.set	reorder

	jal	DumpAicRegisters
	la	$4,$LC8
	jal	Puts
	move	$4,$16
	#.set	volatile
	sw	$17,12($18)
	#.set	novolatile
	.set	noreorder
	.set	nomacro
	jal	Puts
	li	$16,102			# 0x00000066
	.set	macro
	.set	reorder

	jal	DumpAicRegisters
	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,111			# 0x0000006f
	.set	macro
	.set	reorder

	.set	noreorder
	.set	nomacro
	jal	PutChar
	li	$4,107			# 0x0000006b
	.set	macro
	.set	reorder

$L4:
	.set	noreorder
	.set	nomacro
	jal	PutChar
	move	$4,$16
	.set	macro
	.set	reorder

	lw	$31,32($sp)
	lw	$19,28($sp)
	lw	$18,24($sp)
	lw	$17,20($sp)
	lw	$16,16($sp)
	#nop
	.set	noreorder
	.set	nomacro
	j	$31
	addu	$sp,$sp,40
	.set	macro
	.set	reorder

	.end	main

	.globl Delay .text
	.globl GetChar .text
	.globl PutChar .text
	.globl PutWord .text
	.globl Puts .text
