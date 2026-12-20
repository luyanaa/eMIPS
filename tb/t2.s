#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    mult  $s1,$s2              //		memory[3] = {`SPEC,`s_1,`s_2,10'b0,`MULT};
    slt   $t0,$s1,$s2          //		memory[4] = {`SPEC,`s_1,`s_2,`t_0,5'b0,`SLT};
    sltu  $t1,$s1,$s2          //		memory[5] = {`SPEC,`s_1,`s_2,`t_1,5'b0,`SLTU};
    mfhi  $t4                  //		memory[6] = {`SPEC,10'b0,`t_4,5'b0,`MFHI};
    mflo  $t5                  //		memory[7] = {`SPEC,10'b0,`t_5,5'b0,`MFLO};
    slt   $t2,$s2,$s1          //		memory[8] = {`SPEC,`s_2,`s_1,`t_2,5'b0,`SLT};
    sltu  $t3,$s2,$s1          //		memory[9] = {`SPEC,`s_2,`s_1,`t_3,5'b0,`SLTU};
    multu $s1,$s2              //		memory[10] = {`SPEC,`s_1,`s_2,10'b0,`MULTU};
    sll   $t6,$s1,2            //		memory[11] = {`SPEC,5'b0,`s_1,`t_6,5'h2,`SLL};
    sllv  $t7,$s1,$s2          //		memory[12] = {`SPEC,`s_2,`s_1,`t_7,5'h0,`SLLV};
    srl   $s6,$s2,4            //		memory[13] = {`SPEC,5'b0,`s_2,`s_6,5'h4,`SRL};
    srlv  $s7,$s2,$s1          //		memory[14] = {`SPEC,`s_1,`s_2,`s_7,5'h0,`SRLV};	
    mfhi  $t4                  //		memory[15] = {`SPEC,10'b0,`t_4,5'b0,`MFHI};
    mflo  $t5                  //		memory[16] = {`SPEC,10'b0,`t_5,5'b0,`MFLO};

	b     start
END(start)
