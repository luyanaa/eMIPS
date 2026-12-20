#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};
    sb    $s0,0xc($s0)         //		memory[3] = {`SB,`s_0,`s_0,16'hC};
    sb    $s0,0xd($s0)         //		memory[4] = {`SB,`s_0,`s_0,16'hD};
    sb    $s0,0xe($s0)         //		memory[5] = {`SB,`s_0,`s_0,16'hE};
    sb    $s0,0xf($s0)         //		memory[6] = {`SB,`s_0,`s_0,16'hF};
    sb    $s1,0x10($s0)        //		memory[7] = {`SB,`s_0,`s_1,16'h10};
    sb    $s1,0x11($s0)        //		memory[8] = {`SB,`s_0,`s_1,16'h11};
    sb    $s1,0x12($s0)        //		memory[9] = {`SB,`s_0,`s_1,16'h12};
    sb    $s1,0x13($s0)        //		memory[10] = {`SB,`s_0,`s_1,16'h13};
    sh    $s1,0x14($s0)        //		memory[11] = {`SH,`s_0,`s_1,16'h14};
    sh    $s1,0x16($s0)        //		memory[12] = {`SH,`s_0,`s_1,16'h16};
    sh    $s2,0x18($s0)        //		memory[13] = {`SH,`s_0,`s_2,16'h18};
    sh    $s2,0x1a($s0)        //		memory[14] = {`SH,`s_0,`s_2,16'h1A};
    swl   $s1,0x22($s0)        //		memory[15] = {`SWL,`s_0,`s_1,16'h22};
    swr   $s1,0x25($s0)        //		memory[16] = {`SWR,`s_0,`s_1,16'h25};

	b     start
END(start)
