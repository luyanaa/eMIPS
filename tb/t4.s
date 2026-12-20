#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    addi  $t0,$s1,0xbbbb       //		memory[3] = {`ADDI,`s_1,`t_0,16'hBBBB};
    addi  $t1,$s2,0xdddd       //		memory[4] = {`ADDI,`s_2,`t_1,16'hDDDD};
    addiu $t2,$s1,0xbbbb       //		memory[5] = {`ADDIU,`s_1,`t_2,16'hBBBB};
    addiu $t3,$s2,0xdddd       //		memory[6] = {`ADDIU,`s_2,`t_3,16'hDDDD};
    andi  $t4,$s1,0xeeee       //		memory[7] = {`ANDI,`s_1,`t_4,16'hEEEE};
    andi  $t5,$s2,0xeeee       //		memory[8] = {`ANDI,`s_2,`t_5,16'hEEEE};
    ori   $t6,$s1,0x9999       //		memory[9] = {`ORI,`s_1,`t_6,16'h9999};
    ori   $t7,$s2,0x9999       //		memory[10] = {`ORI,`s_2,`t_7,16'h9999};
    xori  $s6,$s1,0xffff       //		memory[11] = {`XORI,`s_1,`s_6,16'hFFFF};
    xori  $s7,$s2,0xffff       //		memory[12] = {`XORI,`s_2,`s_7,16'hFFFF};
    slti  $s5,$s0,0x6666       //		memory[13] = {`SLTI,`s_0,`s_5,16'h6666};
    sltiu $s4,$s2,0x3333       //		memory[14] = {`SLTIU,`s_2,`s_4,16'h3333};
    lui   $s3,0x1111           //		memory[15] = {`LUI,5'b0,`s_3,16'h1111};
    lui   $s3,0xffff           //		memory[16] = {`LUI,5'b0,`s_3,16'hFFFF};
 
	b     start
END(start)
