#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    mfc0  $s3, $15             //  		memory[3] = {`COP0,`MF,`s_3,5'b01111,11'b0};
    sw    $s3,0xc($s0)         //		memory[4] = {`SW,`s_0,`s_3,16'hC};
    ori   $s3,$s3,0x9999       //		memory[5] = {`ORI,`s_3,`s_3,16'h9999};
    mtc0  $s3,$15              //		memory[6] = {`COP0,`MT,`s_3,5'b01111,11'b0};
    mfc0  $s4,$12              //		memory[7] = {`COP0,`MF,`s_4,5'b1100,11'b0};
    sw    $s4,0x10($s0)        //		memory[8] = {`SW,`s_0,`s_4,16'h10};
    ori   $s5,$s5,0x100        //		memory[9] = {`ORI,`s_5,`s_5,16'h0100};
    or    $s4,$s5,$s4          //		memory[10] = {`SPEC,`s_4,`s_5,`s_4,5'b0,`OR};
    mtc0  $s4,$12              //		memory[11] = {`COP0,`MT,`s_4,5'b1100,11'b0};
    mfc0  $s6,$12              //		memory[12] = {`COP0,`MF,`s_6,5'b1100,11'b0};
    addi  $s7,$zero,0xfffe     //		memory[13] = {`ADDI,`r_0,`s_7,16'hFFFE};
    addi  $t0,$zero,0x19       //		memory[14] = {`ADDI,`r_0,`t_0,16'h19};
    sllv  $s7,$s7,$t0          //		memory[15] = {`SPEC,`t_0,`s_7,`s_7,5'b0,`SLLV};
    and   $s6,$s6,$s7          //		memory[16] = {`SPEC,`s_7,`s_6,`s_6,5'b0,`AND};

	b     start
END(start)
