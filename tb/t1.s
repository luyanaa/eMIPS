#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    addu  $t1,$zero,$s1        // 		memory[3] = {`SPEC,`r_0,`s_1,`t_1,5'b0,`ADDU};
    addu  $t2,$zero,$s2        //		memory[4] = {`SPEC,`r_0,`s_2,`t_2,5'b0,`ADDU};
    or    $t3,$t2,$t1          //		memory[5] = {`SPEC,`t_1,`t_2,`t_3,5'b0,`OR};
    or    $t4,$t1,$t2          //		memory[6] = {`SPEC,`t_2,`t_1,`t_4,5'b0,`OR};
    and   $t5,$t1,$t2          //		memory[7] = {`SPEC,`t_1,`t_2,`t_5,5'b0,`AND};
    and   $t6,$t2,$t1          //		memory[8] = {`SPEC,`t_2,`t_1,`t_6,5'b0,`AND};
    xor   $t7,$t1,$t2          //		memory[9] = {`SPEC,`t_1,`t_2,`t_7,5'b0,`XOR};
    xor   $s3,$t2,$t1          //		memory[10] = {`SPEC,`t_2,`t_1,`s_3,5'b0,`XOR};
    nor   $s4,$t1,$t2          //		memory[11] = {`SPEC,`t_1,`t_2,`s_4,5'b0,`NOR};
    nor   $s5,$t2,$t1          //		memory[12] = {`SPEC,`t_2,`t_1,`s_5,5'b0,`NOR};
    sw    $t3, 0xc($s0)        //		memory[13] = {`SW,`s_0,`t_3,16'hC};
    sw    $t5, 0x10($s0)       //		memory[14] = {`SW,`s_0,`t_5,16'h10};
    sw    $t7, 0x14($s0)       //		memory[15] = {`SW,`s_0,`t_7,16'h14};
    sw    $s4, 0x18($s0)       //		memory[16] = {`SW,`s_0,`s_4,16'h18};
	b     start
END(start)
