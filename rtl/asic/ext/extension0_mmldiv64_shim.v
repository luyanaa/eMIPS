/* Copyright (c) Microsoft Corporation. All rights reserved.			*/

/*********************************************************************/
/* Company:		Microsoft Research (MSR)										*/
/*					Microsoft Corporation											*/
/* Group:		Embedded Systems Group											*/
/* Engineer: 	Richard Neil Pittman												*/
/*					Bharat Sukhwani													*/
/*																							*/
/* Project Name:	eMIPS Dynamically Extensible Processor					*/
/* Design Name:	eMIPSv1															*/
/* Module Name:	extension0_mmlite_div64										*/
/* Target Devices:	Xilinx Virtex 4 FPGA (xc4vlx25-10ff668)			*/
/* Tool versions:		8.2i sp 3 and 8.2i sp1 PR								*/
/* Description:																		*/
/*																							*/
/*	EXTENSION0 is an instantiation of an eMIPS Extension.  This			*/
/*	serves as a wrapper module with the Extension interface defined.	*/
/*	To insert an Extension into the design for a build it is				*/
/*	instantiated inside of this wrapper an connected to the				*/
/*	appropriate interfaces.  The EXTENSION0 includes interfaces to		*/
/*	the pipeline stages, register file and memory.							*/
/*																							*/
/* Dependencies:																		*/
/*																							*/
/* Revision:																			*/
/* Revision	0.0	-	Pre Release													*/
/* Revision	1.0	-	First General Release									*/
/* Revision	1.1	-	Bug Fixes, see Manual									*/
/*																							*/
/* Additional Comments:																*/
/*																							*/
/*********************************************************************/

`timescale 1ns / 1ps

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
											/* Multiplexed: */
											/* 	Peripheral Memory Addresss */
											/* 	Memory Address Monitor */
	input [31:0]	MDATA_IN,		/* Memory Data In */
											/* Multiplexed: */
											/* 	Memory Data In */
											/* 	Peripheral Memory Data In */
											/* 	Memory Data Monitor */
	input 			MDATA_VLD_IN,	/* Memory Data Valid */
	input 			OE_IN,			/* Peripheral Output Enable */
											/* Multiplexed: */
											/* 	Peripheral Output Enable */
											/* 	Memory Output Enable Monitor */
	input [31:0]	PC,				/* Current PC External */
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
											/* Multiplexed: */
											/* 	Peripheral Write Enable */
											/* 	Memory Write Enable Monitor */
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
											/* Multiplexed: */
											/* 	Next PC */
											/* 	Exception Address */
											/* 	PC Execute Phase */
											/* 	PC Memory Access Phase */
	output 			HLS_OUT,			/* Halfword Load/Store */
	output			INT_OUT,			/* Interrupt */
	output [31:0]	MADDR_OUT,		/* Memory Address */
	output [31:0]	MDATA_OUT,		/* Memory Data Out */
											/* Multiplexed: */
											/* 	Memory Data Out */
											/* 	Peripheral Memory Data Out */
	output			MLOCK_OUT,		/* Memory Automic Lock */
	output			MOE_OUT,			/* Memory Output Enable */
	output			MWE_OUT,			/* Memory Write Enable */
	output			MY_ADDR_OUT,	/* */
	output			PCNEXT,			/* Conditional PC Update */
	output			PI,				/* Passive/Parrallel Instruction */
	output			PRESENT_OUT,	/* */
	output			PRIVILEGE_OUT,	/* */
	output [4:0]	RDREG1,			/* Register Read Port 1 Register Number */
											/* Multiplexed: */
											/* 	Register Read Port 1 Register Number */
											/* 	Register Write Port 1 Register Number */
											/* 	Write Register Execute Phase */
											/* 	Write Register Memory Access Phase */
	output [4:0]	RDREG2,			/* Register Read Port 2 Register Number */
											/* Multiplexed: */
											/* 	Register Read Port 2 Register Number */
											/* 	Register Write Port 2 Register Number */
											/* 	<0> Register Write Enable Execute Phase */
											/*		<0> Register Write Enable Memory Access Phase */
											/* 	<1> Memory to Register Execute Phase */
											/* 	<1> Memory to Register Memory Acess Phase */
											/* 	<3> Load/Store Conditional Execute Phase */
											/* 	<4> Extended Memory Data Execute Phase */
	output [4:0]	RDREG3,			/* Register Read Port 3 Register Number */
											/* Multiplexed: */
											/* 	Register Read Port 3 Register Number */
											/* 	Exception Code [4:0] */
	output [4:0]	RDREG4,			/* Register Read Port 4 Register Number */
											/* Multiplexed: */
											/* 	Register Read Port 4 Register Number */
											/* 	<0> Memory Write Execute Phase */
											/* 	<1> Memory Read Execute Phase */
											/* 	<1:0> Data Address [1:0] Memory Access Phase */
											/*		<2> Right/Left Unaligned Load/Store Execute Phase */
											/*		<2> Right/Left Unaligned Load/Store Memory Access Phase */
											/* 	<3> Byte Load/Store Execute Phase */
											/* 	<3> Byte/Halfword Load/Store Memory Acess Phase */
											/* 	<4> Halfword Load/Store Execute */
	output			REGWRITE1,		/* Register Write Port 1 Write Enable */
	output			REGWRITE2,		/* Register Write Port 2 Write Enable */
	output			REMA,				/* Re-enter at Memory Access */
	output			REWB,				/* Re-enter at Writeback */
	output			RI,				/* Reserved/Recognized Instruction */
	output			RNL_OUT,			/* Memory Right/Left Unaligned Load/Store */
	output			WANT_INTR_OUT,	/* */
	output [31:0]	WRDATA1,			/* Register Write Port 1 Data */
											/* Multiplexed: */
											/* 	Register Write Port 1 Data */
											/* 	ALU Result Execute Phase */
											/* 	ALU Result Memory Access Phase */
	output [31:0]	WRDATA2,			/* Register Write Port 2 Data */
											/* Multiplexed: */
											/* 	Register Write Port 2 Data */
											/* 	Register 2 Data Execute Phase */
											/* 	Memory Data Out Memory Access Phase */
	output			TX,
	output			fspecial			/* Register type selector on RegPort interface 1. (0=GPR, 1=other regs) */,
    // ASIC shim: fabric CFU pins (tied off for mmldiv64 isolation experiment)
    output wire         fab_req_valid,
    output wire [1:0]   fab_req_op,
    output wire [31:0]  fab_rs1,
    output wire [31:0]  fab_rs2,
    input  wire         fab_resp_done,
    input  wire [31:0]  fab_resp_data,
    output wire         fab_rst_n
	);

/*****Unused Signals****************************************************************/

	/*			BAT_EN_IN				*/
	assign	BLS_OUT			=	1'b0;
	assign	DNE_OUT			=	1'b1;
	/*			ENEXT						*/
	assign	EXC 				=	1'b0;
	assign	EXC_OUT 			=	1'b0;
	/*			EXTCLK_EN				*/
	/*			EXTNOP_EX				*/
	assign	fspecial			=	1'b0;
	assign	HLS_OUT 			=	1'b0;
	assign	INT_OUT 			=	1'b0;
	/*			LDEXT						*/
	/*			MADDR_IN					*/
	assign	MADDR_OUT		=	1'b0;
	/*			MDATA_IN					*/
	assign	MDATA_OUT		=	32'b0;
	/*			MDATA_VLD_IN			*/
	assign	MLOCK_OUT 		=	1'b0;
	assign	MOE_OUT 			=	1'b0;
	assign	MWE_OUT			=	1'b0;
	assign	MY_ADDR_OUT		=	1'b0;
	/*			OE_IN						*/
	assign	PI 				=	1'b0;
	assign	PRESENT_OUT		=	1'b0;
	assign	PRIVILEGE_OUT	=	1'b0;
	/*			REGWRITE1_RG			*/
	/*			REGWRITE2_RG			*/
	assign	REMA				=	1'b0;
	assign	RNL_OUT			=	1'b0;
	/*			RX							*/
	/*			SRT						*/
	/*			WE_IN						*/
	assign	TX					=	1'b1;
	assign	WANT_INTR_OUT	=	1'b0;
	/*			WRDATA2_RG				*/
	/*			WRDATA1_RG				*/
	/*			WRREG1_RG				*/
	/*			WRREG2_RG				*/
	
/*****MMLite Divide 64 bit****************************************************************/

	mmlite_div64 mmldiv64(
		.ACK(ACK),
		.CLK(CLK),
		.EN(EN),
		.EXCEXT(EXCEXT),
		.EXTADD(EXTADD),
		.EXTNOP_MA(EXTNOP_MA),
		.GR(GR),
		.INSTR(INSTR),
		.PC(PC),
		.PCLK(PCLK),
		.PCNEXT(PCNEXT),
		.RDREG1(RDREG1),
		.RDREG1DATA(RDREG1DATA),
		.RDREG2(RDREG2),
		.RDREG2DATA(RDREG2DATA),
		.RDREG3(RDREG3),
		.RDREG3DATA(RDREG3DATA),
		.RDREG4(RDREG4),
		.RDREG4DATA(RDREG4DATA),
		.REGFULL(REGFULL),
		.REGEMPTY(REGEMPTY),
		.REGRDY(REGRDY),
		.REGWRITE1(REGWRITE1),
		.REGWRITE2(REGWRITE2),
		.RESET(RESET),
		.REWB(REWB),
		.RI(RI),
		.WRDATA1(WRDATA1),
		.WRDATA2(WRDATA2)
		);

    // ASIC shim tie-offs: mmldiv64 has no fabric CFU interface.
    assign fab_req_valid = 1'b0;
    assign fab_req_op    = 2'b0;
    assign fab_rs1       = 32'b0;
    assign fab_rs2       = 32'b0;
    assign fab_rst_n     = 1'b0;
    wire _unused_fab = &{1'b0, fab_resp_done, fab_resp_data};

endmodule
