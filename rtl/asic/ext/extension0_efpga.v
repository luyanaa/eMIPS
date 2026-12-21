`timescale 1ns / 1ps
`default_nettype none

// extension0 wrapper for the eMIPS ASIC integration: presents the standard
// extension0 module name/port set expected by the top level, and forwards the
// CFU request/response pins of ext0_efpga_bridge to the eFPGA fabric instance
// in MIPSPL_ASIC.
module extension0(
/*****Ports****************************************************************/
	/* INPUT PORTS */
	input				BAT_EN_IN,		/* */
	input [1:0]		BYTES,			/* */
	input 			CLK,				/* System Clock 50 - 100 MHZ */
	input 			EN,				/* Enable */
	input 			ENEXT,			/* Execution Enable */
	input 			EXCEXT,			/* Exception Flush */
	input				EXTCLK_EN,	/* */
	input 			EXTNOP_EX,		/* Extension Bubble in Execute Phase */
	input 			EXTNOP_MA,		/* Extension Bubble in Memory Access Phase */
	input 			GR,				/* Grant Pipeline Resources */
	input [31:0]	INSTR,			/* Current Instruction */
	input				LDEXT,	/* */
	input [31:0]	MADDR_IN,		/* Peripheral Memory Addresss */
	input [31:0]	MDATA_IN,		/* Memory Data In */
	input 			MDATA_VLD_IN,	/* Memory Data Valid */
	input 			OE_IN,			/* Peripheral Output Enable */
	input [31:0]	PC,				/* Current PC */
	input 			PCLK,				/* Pipeline Clock */
	input [31:0]	RDREG1DATA,		/* Register Read Port 1 Register Data */
	input [31:0]	RDREG2DATA,		/* Register Read Port 2 Register Data */
	input [31:0]	RDREG3DATA,		/* Register Read Port 3 Register Data */
	input [31:0]	RDREG4DATA,		/* Register Read Port 4 Register Data */
	input 			REGEMPTY,		/* Register Write Buffer Empty */
	input 			REGFULL,			/* Register Write Buffer Full */
	input 			REGRDY,			/* Register Write Buffer Ready */
	input 			REGWRITE1_RG,	/* Register Write Port 1 Write Enable Monitor */
	input 			REGWRITE2_RG,	/* Register Write Port 2 Write Enable Monitor */
	input 			RESET,			/* System Reset */
	input				SRT,	/* */
	input 			WE_IN,			/* Peripheral Write Enable */
	input [31:0]	WRDATA1_RG,		/* Register Write Port 1 Data Monitor */
	input [31:0]	WRDATA2_RG,		/* Register Write Port 2 Data Monitor */
	input [4:0]		WRREG1_RG,		/* Register Write Port 1 Register Number Monitor */
	input [4:0]		WRREG2_RG,		/* Register Write Port 2 Register Number Monitor */
	input 			RX,
	/* OUTPUT PORTS */
	output			ACK,				/* Enable Acknowledged */
	output			BLS_OUT,			/* Byte Load/Store */
	output			DNE_OUT,			/* */
	output			EXC,				/* Exception */
	output			EXC_OUT,			/* Exception M */
	output [31:0]	EXTADD,			/* Extension Address */
	output 			HLS_OUT,			/* Halfword Load/Store */
	output			INT_OUT,			/* Interrupt */
	output [31:0]	MADDR_OUT,		/* Memory Address */
	output [31:0]	MDATA_OUT,		/* Memory Data Out */
	output			MLOCK_OUT,		/* Memory Automic Lock */
	output			MOE_OUT,			/* Memory Output Enable */
	output			MWE_OUT,			/* Memory Write Enable */
	output			MY_ADDR_OUT,	/* */
	output			PCNEXT,			/* Conditional PC Update */
	output			PI,				/* Passive/Parrallel Instruction */
	output			PRESENT_OUT,	/* */
	output			PRIVILEGE_OUT,	/* */
	output [4:0]	RDREG1,			/* Register Read Port 1 Register Number */
	output [4:0]	RDREG2,			/* Register Read Port 2 Register Number */
	output [4:0]	RDREG3,			/* Register Read Port 3 Register Number */
	output [4:0]	RDREG4,			/* Register Read Port 4 Register Number */
	output			REGWRITE1,		/* Register Write Port 1 Write Enable */
	output			REGWRITE2,		/* Register Write Port 2 Write Enable */
	output			REMA,				/* Re-enter at Memory Access */
	output			REWB,				/* Re-enter at Writeback */
	output			RI,				/* Reserved/Recognized Instruction */
	output			RNL_OUT,			/* Memory Right/Left Unaligned Load/Store */
	output			WANT_INTR_OUT,	/* */
	output [31:0]	WRDATA1,			/* Register Write Port 1 Data */
	output [31:0]	WRDATA2,			/* Register Write Port 2 Data */
	output			TX,
	output			fspecial,			/* Register type selector on RegPort interface 1 */
	/* Fabric CFU interface (toward eFPGA_top_bridge instance) */
	output			fab_req_valid,
	output [1:0]	fab_req_op,
	output [31:0]	fab_rs1,
	output [31:0]	fab_rs2,
	input				fab_resp_done,
	input [31:0]	fab_resp_data,
	output			fab_rst_n
);

	ext0_efpga_bridge bridge(
		.BAT_EN_IN(BAT_EN_IN),
		.BYTES(BYTES),
		.CLK(CLK),
		.EN(EN),
		.ENEXT(ENEXT),
		.EXCEXT(EXCEXT),
		.EXTCLK_EN(EXTCLK_EN),
		.EXTNOP_EX(EXTNOP_EX),
		.EXTNOP_MA(EXTNOP_MA),
		.GR(GR),
		.INSTR(INSTR),
		.LDEXT(LDEXT),
		.MADDR_IN(MADDR_IN),
		.MDATA_IN(MDATA_IN),
		.MDATA_VLD_IN(MDATA_VLD_IN),
		.OE_IN(OE_IN),
		.PC(PC),
		.PCLK(PCLK),
		.RDREG1DATA(RDREG1DATA),
		.RDREG2DATA(RDREG2DATA),
		.RDREG3DATA(RDREG3DATA),
		.RDREG4DATA(RDREG4DATA),
		.REGEMPTY(REGEMPTY),
		.REGFULL(REGFULL),
		.REGRDY(REGRDY),
		.REGWRITE1_RG(REGWRITE1_RG),
		.REGWRITE2_RG(REGWRITE2_RG),
		.RESET(RESET),
		.SRT(SRT),
		.WE_IN(WE_IN),
		.WRDATA1_RG(WRDATA1_RG),
		.WRDATA2_RG(WRDATA2_RG),
		.WRREG1_RG(WRREG1_RG),
		.WRREG2_RG(WRREG2_RG),
		.RX(RX),
		.ACK(ACK),
		.BLS_OUT(BLS_OUT),
		.DNE_OUT(DNE_OUT),
		.EXC(EXC),
		.EXC_OUT(EXC_OUT),
		.EXTADD(EXTADD),
		.HLS_OUT(HLS_OUT),
		.INT_OUT(INT_OUT),
		.MADDR_OUT(MADDR_OUT),
		.MDATA_OUT(MDATA_OUT),
		.MLOCK_OUT(MLOCK_OUT),
		.MOE_OUT(MOE_OUT),
		.MWE_OUT(MWE_OUT),
		.MY_ADDR_OUT(MY_ADDR_OUT),
		.PCNEXT(PCNEXT),
		.PI(PI),
		.PRESENT_OUT(PRESENT_OUT),
		.PRIVILEGE_OUT(PRIVILEGE_OUT),
		.RDREG1(RDREG1),
		.RDREG2(RDREG2),
		.RDREG3(RDREG3),
		.RDREG4(RDREG4),
		.REGWRITE1(REGWRITE1),
		.REGWRITE2(REGWRITE2),
		.REMA(REMA),
		.REWB(REWB),
		.RI(RI),
		.RNL_OUT(RNL_OUT),
		.WANT_INTR_OUT(WANT_INTR_OUT),
		.WRDATA1(WRDATA1),
		.WRDATA2(WRDATA2),
		.TX(TX),
		.fspecial(fspecial),
		.fab_req_valid(fab_req_valid),
		.fab_req_op(fab_req_op),
		.fab_rs1(fab_rs1),
		.fab_rs2(fab_rs2),
		.fab_resp_done(fab_resp_done),
		.fab_resp_data(fab_resp_data),
		.fab_rst_n(fab_rst_n)
		);

endmodule
