#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
	mfhi  $t0                  //		memory[3] = {`SPEC,10'b0,`t_0,5'b0,`MFHI};
    mflo  $t1                  //		memory[4] = {`SPEC,10'b0,`t_1,5'b0,`MFLO};
    mthi  $s2                  //		memory[5] = {`SPEC,`s_2,15'b0,`MTHI};
    mtlo  $s1                  //		memory[6] = {`SPEC,`s_1,15'b0,`MTLO};
    mfhi  $t2                  //		memory[7] = {`SPEC,10'b0,`t_2,5'b0,`MFHI};
    mflo  $t3                  //		memory[8] = {`SPEC,10'b0,`t_3,5'b0,`MFLO};
    div   $zero,$s1,$s2        //		memory[9] = {`SPEC,`s_1,`s_2,10'b0,`DIV};
    mfhi  $t4                  //		memory[10] = {`SPEC,10'b0,`t_4,5'b0,`MFHI};
    mflo  $t5                  //		memory[11] = {`SPEC,10'b0,`t_5,5'b0,`MFLO};
    mthi  $t5                  //		memory[12] = {`SPEC,`t_5,15'b0,`MTHI};
    mtlo  $t4                  //		memory[13] = {`SPEC,`t_4,15'b0,`MTLO};
    mfhi  $t6                  //		memory[14] = {`SPEC,10'b0,`t_6,5'b0,`MFHI};
    mflo  $t7                  //		memory[15] = {`SPEC,10'b0,`t_7,5'b0,`MFLO};
    divu  $zero,$s1,$s2        //		memory[16] = {`SPEC,`s_1,`s_2,10'b0,`DIVU};
 
	b     start
END(start)
