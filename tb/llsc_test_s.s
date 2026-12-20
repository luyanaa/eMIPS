#include <mips/mips_asm.h>
#define __ASSEMBLER__ 1
#include <mips/ml40x.h>

		_EXPORT(loadlink)
		_EXPORT(storeconditional)
		_EXPORT(loadext0)
		_EXPORT(unloadext0)
		_EXPORT(enableext0)
		_EXPORT(disableext0)
		_EXPORT(trapext0)
		_EXPORT(notrapext0)
		_EXPORT(perext0)
		_EXPORT(notperext0)
		_EXPORT(privext0)
		_EXPORT(notprivext0)
		_EXPORT(enableclkext0)
		_EXPORT(disableclkext0)

		.set noreorder

/* UINT32 loadlink(UINT32 a0)
 * performs loadlink at given address
 */
 
ENTRY(loadlink)
	nop
	ll		$v0,0($a0)
	jr		$ra
	nop
END(loadlink)

/* UINT32 storeconditional(UINT32 a0, UINT32 a1)
 * performs a storeconditional at given address
 */
 
ENTRY(storeconditional)
	nop
	sc		$a1,0($a0)
	add		$v0,$a1,$zero
	jr		$ra
	nop
END(storeconditional)

/* void loadext0(void);
 * raises load bit of extension0
 */
 
ENTRY(loadext0)
	nop
	li		$t0,2
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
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
	jr		$ra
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
	jr		$ra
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
	jr		$ra
	nop
 END(disableext0)
 
/* void trapext0(void);
 * raises trap bit of extension0
 */
 
ENTRY(trapext0)
	nop
	li		$t0,4
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(trapext0)
 
/* void notrapext0(void);
 * lowers trap bit of extension0
 */ 
 
ENTRY(notrapext0)
	nop
	li		$t2,1
	subu	$t2,$zero,$t2
	li		$t0,4
	xor		$t0,$t0,$t2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(notrapext0)

/* void perext0(void);
 * raises peripheral bit of extension0
 */
 
ENTRY(perext0)
	nop
	li		$t0,32
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(perext0)

/* void notperext0(void);
 * lowers peripheral bit of extension0
 */
 
ENTRY(notperext0)
	nop
	li		$t2,1
	subu	$t2,$zero,$t2
	li		$t0,32
	xor		$t0,$t0,$t2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(notperext0) 

/* void privext0(void);
 * raises privilege bit of extension0
 */

ENTRY(privext0)
	nop
	li		$t0,64
	mfc0	$t1,$s0
	or		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(privext0)

/* void notprivext0(void);
 * lowers privilege bit of extension0
 */

ENTRY(notprivext0)
	nop
	li		$t2,1
	subu	$t2,$zero,$t2
	li		$t0,64
	xor		$t0,$t0,$t2
	mfc0	$t1,$s0
	and		$t0,$t0,$t1
	mtc0	$t0,$s0
	jr		$ra
	nop
END(notprivext0) 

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
 