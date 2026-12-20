#include <mips/mips_asm.h>
        _EXPORT(start)
        
        .set noreorder
        .set noat
        .set nomacro

ENTRY(start)
	lw    $s0, 0x4c($zero)     //       memory[0] = {`LW,`r_0,`s_0,16'h004C};
    lw    $s1, 4($s0)          //		memory[1] = {`LW,`s_0,`s_1,16'h0004};
    lw    $s2, 8($s0)          //		memory[2] = {`LW,`s_0,`s_2,16'h0008};

	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
    //bnel  $t3,$t4,.-0x44       //		//memory[17] = {`BNEL,`t_3,`t_4,16'hFFEE};
    j     0x3*4                //		memory[17] = {`J,26'h3};
    //jal   0x3*4                //		//memory[17] = {`JAL,26'h3};
    add   $t2,$t2,$t2          //		memory[18] = {`SPEC,`t_2,`t_2,`t_2,5'b0,`ADD};
    .int  0x4c                 //		memory[19] = 32'h0000004C;
    .int  0x55555555           //		memory[20] = 32'h55555555;
    .int  0x99999999           //		memory[21] = 32'h99999999;
    //.int  0x99999999           //		//memory[20] = 32'h99999999;
    //.int  0x55555555           //		//memory[21] = 32'h55555555;
    //.int  0x0                  //		//memory[20] = 32'h0;
    //.int  0x0                  //		//memory[21] = 32'h0;
    //.int  0x01234567           //		//memory[20] = 32'h01234567;
    //.int  0x89ABCDEF           //		//memory[21] = 32'h89ABCDEF;
    //.int  0x45                 //		//memory[20] = 32'h45;
    //.int  0x420                //		//memory[21] = 32'h420;

	b     start
END(start)
