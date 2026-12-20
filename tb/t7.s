#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    addi  $s2,$s2,0x20         //		memory[3] = {`ADDI,`s_2,`s_2,16'h20};
    jalr  $s2,$t0              //		memory[4] = {`SPEC,`s_2,5'b0,`t_0,5'b0,`JALR};
    addi  $s2,$s2,0xfff8       //		memory[5] = {`ADDI,`s_2,`s_2,16'hFFF8};
    jalr  $s2,$t1              //		memory[6] = {`SPEC,`s_2,5'b0,`t_1,5'b0,`JALR};
    addi  $s2,$s2,0x1c         //		memory[7] = {`ADDI,`s_2,`s_2,16'h001C};
    jalr  $s2,$t2              //		memory[8] = {`SPEC,`s_2,5'b0,`t_2,5'b0,`JALR};
    addi  $s2,$s2,0x10         //		memory[9] = {`ADDI,`s_2,`s_2,16'h0010};
    jalr  $s2,$t3              //		memory[10] = {`SPEC,`s_2,5'b0,`t_3,5'b0,`JALR};
    addi  $s2,$s2,0x1000       //		memory[11] = {`ADDI,`s_2,`s_2,16'h1000};

	b     start
END(start)
