#include <mips/mips_asm.h>
#define __ASSEMBLER__ 1
#include <mips/ml40x.h>

        _EXPORT(enableEbug)
        _EXPORT(disableEbug)
        
        .set noreorder

/* void enableEbug(void);
 * raises enable bit of extension0
 */
 
ENTRY(enableEbug)
	li		$t0,0xbb
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr     $ra
	nop
END(enableEbug)
 
/* void disableEbug(void);
 * lowers enable bit of extension0
 */ 

ENTRY(disableEbug)
	li		$t1,2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr     $ra
	nop
 END(disableEbug)
 
 
	.set reorder
 