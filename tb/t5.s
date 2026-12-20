#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    movz  $t0,$s1,$zero        //		memory[3] = {`SPEC,`s_1,`r_0,`t_0,5'b0,`MOVZ};
    movz  $t1,$s1,$s3          //		memory[4] = {`SPEC,`s_1,`s_3,`t_1,5'b0,`MOVZ};
    movz  $t2,$s1,$s1          //		memory[5] = {`SPEC,`s_1,`s_1,`t_2,5'b0,`MOVZ};
    movz  $t3,$s1,$s3          //		memory[6] = {`SPEC,`s_1,`s_2,`t_3,5'b0,`MOVZ};
    movn  $t4,$s2,$zero        //		memory[7] = {`SPEC,`s_2,`r_0,`t_4,5'b0,`MOVN};
    movn  $t5,$s2,$s3          //		memory[8] = {`SPEC,`s_2,`s_3,`t_5,5'b0,`MOVN};
    movn  $t6,$s2,$s2          //		memory[9] = {`SPEC,`s_2,`s_2,`t_6,5'b0,`MOVN};
    movn  $t7,$s2,$s1          //		memory[10] = {`SPEC,`s_2,`s_1,`t_7,5'b0,`MOVN};
    movn  $t4,$s1,$s0          //		memory[11] = {`SPEC,`s_1,`s_0,`t_4,5'b0,`MOVN};
    movn  $t5,$s1,$s0          //		memory[12] = {`SPEC,`s_1,`s_0,`t_5,5'b0,`MOVN};
    movz  $t2,$s2,$t2          //		memory[13] = {`SPEC,`s_2,`t_2,`t_2,5'b0,`MOVZ};
    movz  $t3,$s2,$t3          //		memory[14] = {`SPEC,`s_2,`t_3,`t_3,5'b0,`MOVZ};
    sw    $t3, 0xc($s0)        //		memory[15] = {`SW,`s_0,`t_3,16'hC};
    sw    $t5, 0x10($s0)       //		memory[16] = {`SW,`s_0,`t_5,16'h10};

	b     start
END(start)
