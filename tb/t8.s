#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    lbu   $t0,0x4($s0)         //		memory[3] = {`LBU,`s_0,`t_0,16'h4};
    lbu   $t1,0x5($s0)         //		memory[4] = {`LBU,`s_0,`t_1,16'h5};
    lbu   $t2,0x6($s0)         //		memory[5] = {`LBU,`s_0,`t_2,16'h6};
    lbu   $t3,0x7($s0)         //		memory[6] = {`LBU,`s_0,`t_3,16'h7};
    lb    $t4,0x8($s0)         //		memory[7] = {`LB,`s_0,`t_4,16'h8};
    lb    $t5,0x9($s0)         //		memory[8] = {`LB,`s_0,`t_5,16'h9};
    lb    $t6,0xa($s0)         //		memory[9] = {`LB,`s_0,`t_6,16'hA};
    lb    $t7,0xb($s0)         //		memory[10] = {`LB,`s_0,`t_7,16'hB};
    lhu   $s3,0x4($s0)         //		memory[11] = {`LHU,`s_0,`s_3,16'h4};
    lhu   $s4,0x6($s0)         //		memory[12] = {`LHU,`s_0,`s_4,16'h6};
    lh    $s5,0x8($s0)         //		memory[13] = {`LH,`s_0,`s_5,16'h8};
    lh    $s6,0xa($s0)         //		memory[14] = {`LH,`s_0,`s_6,16'hA};
    lwl   $v0,0x2($s0)         //		memory[15] = {`LWL,`s_0,`v_0,16'h2};
    lwr   $v0,0x5($s0)         //		memory[16] = {`LWR,`s_0,`v_0,16'h5};

	b     start
END(start)
