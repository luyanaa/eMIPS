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
    //syscall                    //		//memory[5] = {`SPEC,20'b0,`SYSCALL};
    //break 0                    //		//memory[5] = {`SPEC,20'b0,`BREAK};
    //teq   $s1,$s2              //		//memory[5] = {`SPEC,`s_1,`s_2,10'b0,`TEQ};
    //teqi  $s2,0x45             //		//memory[5] = {`BCOND,`s_2,`TEQI,16'h45};
    //tge   $s1,$s2              //		//memory[5] = {`SPEC,`s_1,`s_2,10'b0,`TGE};
    tgei  $s1,0x420            //		//memory[5] = {`BCOND,`s_1,`TGEI,16'h420};
    addiu $t2,$s1,0xbbbb       //		memory[6] = {`ADDIU,`s_1,`t_2,16'hBBBB};
    addiu $t3,$s2,0xdddd       //		memory[7] = {`ADDIU,`s_2,`t_3,16'hDDDD};
    jal   0x3*4                //		memory[8] = {`JAL,26'h3};
    add   $t2,$t2,$t2          //		memory[9] = {`SPEC,`t_2,`t_2,`t_2,5'b0,`ADD};

	b     start
END(start)
