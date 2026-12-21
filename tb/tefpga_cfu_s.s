/* efpga_cfu test assembly helpers.
 *
 * Provides the extension0 enable/load CP0 sequence (mirroring
 * mmldiv64_test_s.s) and the four eFPGA CFU custom instructions.
 * The custom instruction encoding is:
 *   opcode[31:26] = 6'b011110 (30), rs = operand 1, rt = operand 2,
 *   rd = $v0 (reg 2), funct[1:0] = operation (0=add, 1=xor, 2=and, 3=or).
 * Result is written to register $v0 through extension register write port 1.
 */

#include <mips/mips_asm.h>
#define __ASSEMBLER__ 1
#include <mips/ml40x.h>

        _EXPORT(loadext0)
        _EXPORT(unloadext0)
        _EXPORT(enableext0)
        _EXPORT(disableext0)
        _EXPORT(enableclkext0)
        _EXPORT(disableclkext0)
        _EXPORT(efpga_add)
        _EXPORT(efpga_xor)
        _EXPORT(efpga_and)
        _EXPORT(efpga_or)

        .set noreorder

#define EFPGA_OP 30
#define _v0reg 2

/* Macro: custom CFU instruction, args in $a0/$a1, result in $v0. */
#define EfpgaInstr(_op_) _DCD ((EFPGA_OP<<26)|(4<<21)|(5<<16)|(_v0reg<<11)|(_op_))

/* eMIPS extension restart discipline (mirrors mmldiv64_test_s.s):
 * the extension restarts the pipeline at CFU+52 (JMPADD = pc + 52).
 * Instructions in the "shadow zone" CFU+4 .. CFU+48 may execute twice --
 * once with stale operands in the pre-stall lead-in, once with correct
 * operands through the restart stream -- so they must be side-effect-free.
 * The instruction at CFU+52 is the true continuation and executes once.
 * Layout below: CFU at +4, twelve NOPs shadow zone (+8..+52 is padded so
 * that jr ra lands exactly at CFU+52 = func+56), then jr ra + delay NOP.
 */
#define EFPGA_CFU_BODY(_op_)	\
	nop;			\
	EfpgaInstr(_op_);	\
	nop; nop; nop; nop;	\
	nop; nop; nop; nop;	\
	nop; nop; nop;		\
	jr		$ra;		\
	nop

/* UINT32 efpga_add(UINT32 a0, UINT32 a1) -- opcode 0x1E funct 0 */
ENTRY(efpga_add)
	nop
	EfpgaInstr(0)
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	jr		$ra
	nop
END(efpga_add)

/* UINT32 efpga_xor(UINT32 a0, UINT32 a1) -- opcode 0x1E funct 1 */
ENTRY(efpga_xor)
	nop
	EfpgaInstr(1)
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	jr		$ra
	nop
END(efpga_xor)

/* UINT32 efpga_and(UINT32 a0, UINT32 a1) -- opcode 0x1E funct 2 */
ENTRY(efpga_and)
	nop
	EfpgaInstr(2)
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	jr		$ra
	nop
END(efpga_and)

/* UINT32 efpga_or(UINT32 a0, UINT32 a1) -- opcode 0x1E funct 3 */
ENTRY(efpga_or)
	nop
	EfpgaInstr(3)
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	jr		$ra
	nop
END(efpga_or)

/* void loadext0(void);
 * raises load bit of extension0
 */

ENTRY(loadext0)
	nop
	li		$t0,2
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr     $ra
	nop
END(loadext0)

/* void unloadext0(void);
 * lowers load bit of extension0
 */

ENTRY(unloadext0)
	nop
	li		$t2,1
	subu	$t2,$zero,$t2
	li		$t0,2
	xor		$t0,$t0,$t2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr     $ra
	nop
END(unloadext0)

/* void enableext0(void);
 * raises enable bit of extension0
 */

ENTRY(enableext0)
	nop
	li		$t0,1
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr     $ra
	nop
END(enableext0)

/* void disableext0(void);
 * lowers enable bit of extension0
 */

ENTRY(disableext0)
	nop
	li		$t2,1
	subu	$t2,$zero,$t2
	li		$t0,1
	xor		$t0,$t0,$t2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr     $ra
	nop
END(disableext0)

/* void enableclkext0(void);
 * raises clock enable bit of extension0
 */

ENTRY(enableclkext0)
	nop
	li		$t0,128
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(enableclkext0)

/* void disableclkext0(void);
 * lowers clock enable bit of extension0
 */

ENTRY(disableclkext0)
	nop
	li		$t2,1
	subu	$t2,$zero,$t2
	li		$t0,128
	xor		$t0,$t0,$t2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(disableclkext0)

	.set reorder
