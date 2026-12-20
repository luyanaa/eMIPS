//@BS: Special instruction to enable the extension

#include <mips/mips_asm.h>
#define __ASSEMBLER__ 1
#include <mips/ml40x.h>

_EXPORT(SpecialInstruction_Ext_En)
        
.set noreorder

/* UINT32 SpecialInstruction_Ext_En(UINT32 a0_r4, UINT32 a1_r5, UINT32 a2_r6, UINT32 a3_r7);
 * Returns: Whatever the special instruction does
 */
ENTRY(SpecialInstruction_Ext_En)
    nop           /* REPLACE this with a "_DCD 0xnnnnnnn" */
    addi	$t0,$zero,0x3
    mtc0	$t0,$s0
    or		$v0,$t1,$zero	// Writing the result to the output (register v0)
    jr		$ra
    nop
END(SpecialInstruction_Ext_En)