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
/* Module Name:	MIPSPL_FPGA3													*/
/* Target Devices:	Xilinx Virtex 4 FPGA (xc4vlx25-10ff668)			*/
/* Tool versions:		8.2i sp 3 and 8.2i sp1 PR								*/
/* Description:																		*/
/*																							*/
/*	MIPSPL_FPGA is the top level module of the eMIPS microprocessor	*/
/*	system design.  All other components are submodules at some level	*/
/*	in the design tree.  All input/output pins are defined here as		*/
/*	well as the partitioning of the fixed design, TISA, from the		*/
/*	reconfigurable Extensions.														*/
/* 																						*/
/* Dependencies:																		*/
/*																							*/
/* Revision:																			*/
/* Revision	0.0	-	Pre Release													*/
/* Revision	1.0	-	First General Release									*/
/* Revision	1.1	-	eBug Extension, Extension Peripherals, Bug		*/
/*							Fixes, see Manual											*/
/*																							*/
/* Additional Comments:																*/
/*																							*/
/*********************************************************************/

`timescale 1ns / 1ps

module MIPSPL_ASIC(
    input  wire       clk25,      /* ULX3S 25 MHz board clock, pin G2 */
    input  wire       btn_reset,  /* ULX3S FIRE button (active high) on R1 */
    input  wire       uart_rx,    /* FTDI USART RX, pin M1 */
    output wire       uart_tx,    /* FTDI USART TX, pin L4 */
    input  wire [3:0] sw,         /* ULX3S DIP switches: E8 D8 D7 E7 */
    output wire [7:0] led         /* ULX3S LEDs: B2 C2 C1 D2 D1 E2 E1 H3 */
);

	/* Phase B board-to-core wiring (replaces MIPSPL_FPGA3 external pins) */
	wire CLK, CLK_IN_PER, RESET, RX, RX2, BRDY, IRQ_SYSACE, SRAMCLK_FB;
	wire BYTE, BYTESEL, CE_FLASH, MODE, NADVLD, NCE_SRAM, NCE_SYSACE;
	wire NOE_MEM, NOE_PER, NRP, NWE_MEM, NWE_PER, SCLK, SRAMCLK, TX, TX2, ZZ;
	wire [23:0] MADDR_OUT;
	wire [3:0]  NBW;
	wire [6:0]  PADDR_OUT;

/*****Signals****************************************************************/

	/* GLOBAL SIGNALS */
	wire			CLK_IN_PER_BUF;		/* System Ace Clock 33 MHZ Buffered */
	wire			DCMLOCK;					/* Digital Clock Manager Lock */
	wire			MEMCLK;					/* Memory Bus Clock 50 - 100 MHZ */
	wire			SRAMCLK_INT;			/* SRAM Clock Internal 50 - 100 MHZ */
	wire			SYSCLK;					/* System Clock 50 - 100 MHZ */
	wire			SYSCLKD10;				/* Timer Clock 10 MHZ */
	wire			USARTCLK;				/* USART Clock 100 MHZ */

	/* BUS SIGNALS */
	wire [31:0]	GPIO_IN;					/* GPIO data in to tristate buffer out to pins */
	wire [31:0]	GPIO_OUT;				/* GPIO data out of tristate buffer in to FPGA */
	wire [31:0]	GPIO_TR;					/* GPIO data pin direction */
	wire [31:0] MDATA_IN;				/* Memory data bus in to tristate buffer out to pins */
	wire [31:0]	MDATA_OUT;				/* Memory data bus out of tristate buffer in to FPGA */
	wire [31:0]	MDATA_TR;				/* Memory data pin direction */
	wire [3:0]	MDATAP_IN;				/* Memory data parity bus in to tristate buffer out to pins */
	wire [3:0]	MDATAP_OUT;				/* Memory data parity bus out of tristate buffer in to FPGA */
	wire [3:0]	MDATAP_TR;				/* Memory data parity pin direction */
	wire [15:0]	PDATA_IN;				/* Peripheral data bus in to tristate buffer out to pins */
	wire [15:0]	PDATA_OUT;				/* Peripheral data bus out of tristate buffer in to FPGA */
	wire [15:0]	PDATA_TR;				/* Peripheral data pin direction */

	/* eFPGA fabric integration (M3) */
	wire			EFPGA_RESETN;			/* EXT_CONFIG loader fabric active-low reset */
	wire [31:0]	EFPGA_SELFWDATA;		/* EXT_CONFIG loader configuration data word */
	wire			EFPGA_SELFWR;			/* EXT_CONFIG loader configuration write strobe */
	wire			fab_req_valid;			/* bridge CFU request strobe */
	wire [1:0]		fab_req_op;				/* bridge CFU operation select */
	wire [31:0]	fab_rs1;				/* bridge CFU operand 1 */
	wire [31:0]	fab_rs2;				/* bridge CFU operand 2 */
	wire			fab_resp_done;			/* fabric CFU response valid */
	wire [31:0]	fab_resp_data;			/* fabric CFU result */
	wire			fab_rst_n;				/* bridge CFU reset */
	wire [95:0]	fab_in_bus;				/* RAM_IO input packing */
	wire [95:0]	fab_out_d_bus;			/* RAM_IO data output */
	wire [47:0]	fab_out_a_bus;			/* RAM_IO address output */
	wire [23:0]	fab_out_c_bus;			/* RAM_IO control output */
	
	/* EXTENSION0 SIGNALS */
	wire 			ACK_EXT0e;				/* Extension 0 Enable Acknowledged External */
	wire 			ACK_EXT0i;				/* Extension 0 Enable Acknowledged Signal Internal */
	wire 			EXC_EXT0e;				/* Extension 0 Exception External */
	wire 			EXC_EXT0i;				/* Extension 0 Exception Internal */
	wire 			EXTCLK_EN_EXT0e;	/* */
	wire 			EXTCLK_EN_EXT0i;	/* */
	wire 			EMPTY_RG_EXT0e;		/* Extension 0 Register Write Buffer Empty External */
	wire 			EMPTY_RG_EXT0i;		/* Extension 0 Register Write Buffer Empty Internal */
	wire 			EN_EXT0e;				/* Extension 0 Enable External */
	wire 			EN_EXT0i;				/* Extension 0 Enable Internal */
	wire 			ENEXT_EXT0e;			/* Extension 0 Execution Enable External */
	wire 			ENEXT_EXT0i;			/* Extension 0 Execution Enable Internal */
	wire 			EXCEXT_EXT0e;			/* Extension 0 Exception Flush External */
	wire 			EXCEXT_EXT0i;			/* Extension 0 Exception Flush Internal */
	wire [31:0]	EXTADD_EXT0e;			/* Extension 0 Extension Address External */
	wire [31:0]	EXTADD_EXT0i;			/* Extension 0 Extension Address Internal */
												/* Multiplexed: */
												/* 	Extension 0 Next PC */
												/* 	Extension 0 Exception Address */
												/* 	Extension 0 PC Execute Phase */
												/* 	Extension 0 PC Memory Access Phase */
	wire 			EXTNOP_EX_EXT0e;		/* Extension 0 Extension Bubble in Execute Phase External */
	wire 			EXTNOP_EX_EXT0i;		/* Extension 0 Extension Bubble in Execute Phase Internal */
	wire 			EXTNOP_MA_EXT0e;		/* Extension 0 Extension Bubble in Memory Access Phase External */
	wire 			EXTNOP_MA_EXT0i;		/* Extension 0 Extension Bubble in Memory Access Phase Internal */
	wire			fspecial_EXT0e;		/* */
	wire			fspecial_EXT0i;		/* */
	wire 			FULL_RG_EXT0e;			/* Extension 0 Register Write Buffer Full External */
	wire 			FULL_RG_EXT0i;			/* Extension 0 Register Write Buffer Full Internal */
	wire 			GR_EXT0e;				/* Extension 0 Grant Pipeline Resources External */
	wire 			GR_EXT0i;				/* Extension 0 Grant Pipeline Resources Internal */
	wire [31:0]	INSTR_EXT0e;			/* Extension 0 Current Instruction External */
	wire [31:0]	INSTR_EXT0i;			/* Extension 0 Current Instruction Internal */
	wire 			LDEXT_EXT0e;				/* Extension 0 Extension Loaded */
	wire 			LDEXT_EXT0i;				/* Extension 0 Extension Loaded */
	wire [1:0]	MBYTES_EXT0e;		/* */
	wire [1:0]	MBYTES_EXT0i;		/* */
	wire [31:0]	PC_EXT0e;				/* Extension 0 Current PC External */
	wire [31:0]	PC_EXT0i;				/* Extension 0 Current PC External */
	wire 			PCLK_EXT0e;				/* Extension 0 Pipeline Clock External */
	wire 			PCLK_EXT0i;				/* Extension 0 Pipeline Clock Internal */
	wire 			PCNEXT_EXT0e;			/* Extension 0 Conditional PC Update External */
	wire 			PCNEXT_EXT0i;			/* Extension 0 Conditional PC Update Internal */
	wire			PER0_MSRT_EXT0e;	/* */
	wire			PER0_MSRT_EXT0i;	/* */
	wire 			PI_EXT0e;				/* Extension 0 Passive/Parrallel Instruction External */
	wire 			PI_EXT0i;				/* Extension 0 Passive/Parrallel Instruction Internal */
	wire [4:0]	RDREG1_EXT0e;			/* Extension 0 Register Read Port 1 Register Number External */
	wire [4:0]	RDREG1_EXT0i;			/* Extension 0 Register Read Port 1 Register Number Internal */
												/* Multiplexed: */
												/* 	Extension 0 Register Read Port 1 Register Number */
												/* 	Extension 0 Register Write Port 1 Register Number */
												/* 	Extension 0 Write Register Execute Phase */
												/* 	Extension 0 Write Register Memory Access Phase */
	wire [31:0]	RDREG1DATA_EXT0e;		/* Extension 0 Register Read Port 1 Register Data External */
	wire [31:0]	RDREG1DATA_EXT0i;		/* Extension 0 Register Read Port 1 Register Data Internal */
	wire [4:0]	RDREG2_EXT0e;			/* Extension 0 Register Read Port 2 Register Number External */
	wire [4:0]	RDREG2_EXT0i;			/* Extension 0 Register Read Port 2 Register Number Internal */
												/* Multiplexed: */
												/* 	Extension 0 Register Read Port 2 Register Number */
												/* 	Extension 0 Register Write Port 2 Register Number */
												/* 	<0> Extension 0 Register Write Enable Execute Phase */
												/*		<0> Extension 0 Register Write Enable Memory Access Phase */
												/* 	<1> Extension 0 Memory to Register Execute Phase */
												/* 	<1> Extension 0 Memory to Register Memory Acess Phase */
												/* 	<3> Extension 0 Load/Store Conditional Execute Phase */
												/* 	<4> Extension 0 Extended Memory Data Execute Phase */
	wire [31:0]	RDREG2DATA_EXT0e;		/* Extension 0 Register Read Port 2 Register Data External */
	wire [31:0]	RDREG2DATA_EXT0i;		/* Extension 0 Register Read Port 2 Register Data Internal */
	wire [4:0]	RDREG3_EXT0e;			/* Extension 0 Register Read Port 3 Register Number External */
	wire [4:0]	RDREG3_EXT0i;			/* Extension 0 Register Read Port 3 Register Number Internal */
												/* Multiplexed: */
												/* 	Extension 0 Register Read Port 3 Register Number */
												/* 	Extension 0 Exception Code [4:0] */
	wire [31:0]	RDREG3DATA_EXT0e;		/* Extension 0 Register Read Port 3 Register Data External */
	wire [31:0]	RDREG3DATA_EXT0i;		/* Extension 0 Register Read Port 3 Register Data Internal */
	wire [4:0]	RDREG4_EXT0e;			/* Extension 0 Register Read Port 4 Register Number External */
	wire [4:0]	RDREG4_EXT0i;			/* Extension 0 Register Read Port 4 Register Number Internal */
												/* Multiplexed: */
												/* 	Extension 0 Register Read Port 4 Register Number */
												/* 	<0> Extension 0 Memory Write Execute Phase */
												/* 	<1> Extension 0 Memory Read Execute Phase */
												/* 	<1:0> Extension 0 Data Address [1:0] Memory Access Phase */
												/*		<2> Extension 0 Right/Left Unaligned Load/Store Execute Phase */
												/*		<2> Extension 0 Right/Left Unaligned Load/Store Memory Access Phase */
												/* 	<3> Extension 0 Byte Load/Store Execute Phase */
												/* 	<3> Extension 0 Byte/Halfword Load/Store Memory Acess Phase */
												/* 	<4> Extension 0 Halfword Load/Store Execute */
	wire [31:0]	RDREG4DATA_EXT0e;		/* Extension 0 Register Read Port 4 Register Data External */
	wire [31:0]	RDREG4DATA_EXT0i;		/* Extension 0 Register Read Port 4 Register Data Internal */
	wire 			REGRDY_EXT0e;			/* Extension 0 Register Write Buffer Ready External */
	wire 			REGRDY_EXT0i;			/* Extension 0 Register Write Buffer Ready Internal */
	wire 			REGWRITE1_EXT0e;		/* Extension 0 Register Write Port 1 Write Enable External */
	wire 			REGWRITE1_EXT0i;		/* Extension 0 Register Write Port 1 Write Enable Internal */
	wire 			REGWRITE1_RG_EXT0e;	/* Extension 0 Register Write Port 1 Write Enable Monitor External */
	wire 			REGWRITE1_RG_EXT0i;	/* Extension 0 Register Write Port 1 Write Enable Monitor Internal */
	wire 			REGWRITE2_EXT0e;		/* Extension 0 Register Write Port 2 Write Enable External */
	wire 			REGWRITE2_EXT0i;		/* Extension 0 Register Write Port 2 Write Enable Internal */
	wire 			REGWRITE2_RG_EXT0e;	/* Extension 0 Register Write Port 2 Write Enable Monitor External */
	wire 			REGWRITE2_RG_EXT0i;	/* Extension 0 Register Write Port 2 Write Enable Monitor Internal */
	wire 			REMA_EXT0e;				/* Extension 0 Re-enter at Memory Access External */
	wire 			REMA_EXT0i;				/* Extension 0 Re-enter at Memory Access Internal */
	wire 			RESET_EXT0e;			/* Extension 0 System Reset External */
	wire 			RESET_EXT0i;			/* Extension 0 System Reset Internal */
	wire 			REWB_EXT0e;				/* Extension 0 Re-enter at Writeback External */
	wire 			REWB_EXT0i;				/* Extension 0 Re-enter at Writeback Internal */
	wire 			RI_EXT0e;				/* Extension 0 Reserved/Recognized Instruction External */
	wire 			RI_EXT0i;				/* Extension 0 Reserved/Recognized Instruction Internal */
	wire [31:0]	W_ADDR_BM_E;			/* Extension 0 Peripheral Memory Addresss Internal */
	wire [31:0]	W_ADDR_TISA_BM;		/* Extension 0 Peripheral Memory Addresss External */
												/* Multiplexed: */
												/* 	Extension 0 Peripheral Memory Addresss */
												/* 	Extension 0 Memory Address Monitor */
	wire			W_BAT_EN_BM_E;			/* */
	wire			W_BAT_EN_TISA_BM;		/* */
	wire 			W_BLS_BM_TISA;			/* Extension 0 Byte Load/Store External */
	wire 			W_BLS_E_BM;				/* Extension 0 Byte Load/Store Internal */
	wire 			W_EXC_BM_TISA;			/* Extension 0 Exception M External */
	wire 			W_EXC_E_BM;				/* Extension 0 Exception M Internal */
	wire 			W_HLS_BM_TISA;			/* Extension 0 Halfword Load/Store External */
	wire 			W_HLS_E_BM;				/* Extension 0 Halfword Load/Store Internal */
	wire 			W_INT_BM_TISA;			/* Extension 0 Interrupt External */
	wire 			W_INT_E_BM;				/* Extension 0 Interrupt Internal */
	wire [31:0]	W_MADDR_BM_TISA;		/* Extension 0 Memory Address External */
	wire [31:0]	W_MADDR_E_BM;			/* Extension 0 Memory Address Internal */
	wire [31:0]	W_MDATA_BM_E;			/* Extension 0 Memory Data In Internal */
	wire [31:0]	W_MDATA_TISA_BM;		/* Extension 0 Memory Data In External */
												/* Multiplexed: */
												/* 	Extension 0 Memory Data In */
												/* 	Extension 0 Peripheral Memory Data In */
												/* 	Extension 0 Memory Data Monitor */
	wire [31:0]	W_MDATA_BM_TISA;		/* Extension 0 Memory Data Out External */	
	wire [31:0]	W_MDATA_E_BM;			/* Extension 0 Memory Data Out Internal */
												/* Multiplexed: */
												/* 	Extension 0 Memory Data Out */
												/* 	Extension 0 Peripheral Memory Data Out */
	wire 			W_MDATAVLD_BM_E;		/* Extension 0 Memory Data Valid Internal */
	wire 			W_MDATAVLD_TISA_BM;	/* Extension 0 Memory Data Valid External */
	wire 			W_MLOCK_BM_TISA;		/* Extension 0 Memory Automic Lock External */
	wire 			W_MLOCK_E_BM;			/* Extension 0 Memory Automic Lock Internal */
	wire 			W_MOE_BM_TISA;			/* Extension 0 Memory Output Enable External */
	wire 			W_MOE_E_BM;				/* Extension 0 Memory Output Enable Internal */
	wire 			W_MWE_BM_TISA;			/* Extension 0 Memory Write Enable External */
	wire 			W_MWE_E_BM;				/* Extension 0 Memory Write Enable Internal */
	wire 			W_OE_BM_E;				/* Extension 0 Peripheral Output Enable Internal */
	wire 			W_OE_TISA_BM;			/* Extension 0 Peripheral Output Enable External */
												/* Multiplexed: */
												/* 	Extension 0 Peripheral Output Enable */
												/* 	Extension 0 Memory Output Enable Monitor */
	wire			W_PER_DNE_BM_TISA;	/* */
	wire			W_PER_DNE_EXT_BM;		/* */
	wire			W_PER_MYADDR_BM_TISA;/* */
	wire			W_PER_MYADDR_EXT_BM;	/* */
	wire 			W_PRESENT_BM_TISA;	/* */
	wire 			W_PRESENT_E_BM;		/* */
	wire			W_PRIVILEGE_BM_TISA;	/* */
	wire			W_PRIVILEGE_E_BM;		/* */
	wire 			W_RNL_BM_TISA;			/* Extension 0 Memory Right/Left Unaligned Load/Store External */
	wire 			W_RNL_E_BM;				/* Extension 0 Memory Right/Left Unaligned Load/Store Internal */
	wire			W_WANT_INTR_BM_TISA;	/* */
	wire 			W_WANT_INTR_E_BM;		/* */
	wire 			W_WE_BM_E;				/* Extension 0 Peripheral Write Enable External */
	wire 			W_WE_TISA_BM;			/* Extension 0 Peripheral Write Enable External */
												/* Multiplexed: */
												/* 	Extension 0 Peripheral Write Enable */
												/* 	Extension 0 Memory Write Enable Monitor */
	wire [31:0]	WRDATA1_EXT0e;			/* Extension 0 Register Write Port 1 Data External */
	wire [31:0]	WRDATA1_EXT0i;			/* Extension 0 Register Write Port 1 Data Internal */
												/* Multiplexed: */
												/* 	Extension 0 Register Write Port 1 Data */
												/* 	Extension 0 ALU Result Execute Phase */
												/* 	Extension 0 ALU Result Memory Access Phase */
	wire [31:0]	WRDATA2_EXT0e;			/* Extension 0 Register Write Port 2 Data External */
	wire [31:0]	WRDATA2_EXT0i;			/* Extension 0 Register Write Port 2 Data Internal */
												/* Multiplexed: */
												/* 	Extension 0 Register Write Port 2 Data */
												/* 	Extension 0 Register 2 Data Execute Phase */
												/* 	Extension 0 Memory Data Out Memory Access Phase */
	wire [31:0]	WRDATA1_RG_EXT0e;		/* Extension 0 Register Write Port 1 Data Monitor External */
	wire [31:0]	WRDATA1_RG_EXT0i;		/* Extension 0 Register Write Port 1 Data Monitor Internal */
	wire [31:0]	WRDATA2_RG_EXT0e;		/* Extension 0 Register Write Port 2 Data Monitor External */
	wire [31:0]	WRDATA2_RG_EXT0i;		/* Extension 0 Register Write Port 2 Data Monitor Internal */
	wire [4:0]	WRREG1_RG_EXT0e;		/* Extension 0 Register Write Port 1 Register Number Monitor External */
	wire [4:0]	WRREG1_RG_EXT0i;		/* Extension 0 Register Write Port 1 Register Number Monitor Internal */
	wire [4:0]	WRREG2_RG_EXT0e;		/* Extension 0 Register Write Port 2 Register Number Monitor External */
	wire [4:0]	WRREG2_RG_EXT0i;		/* Extension 0 Register Write Port 2 Register Number Monitor Internal */
	wire			RX2_EXT0i;				/* */
	wire			TX2_EXT0i;				/* */


	/* Board reset: asynchronous assert from the active-high FIRE button,
	   synchronous release on the 50 MHz core clock (RESET is active low). */
	wire reset_n = ~btn_reset;
	(* ASYNC_REG = "TRUE" *) reg [1:0] reset_sync;
	always @(posedge SYSCLK or negedge reset_n)
	begin
		if (reset_n == 1'b0)
			reset_sync <= 2'b00;
		else
			reset_sync <= {reset_sync[0], 1'b1};
	end
	assign RESET        = reset_sync[1];

	/* 2-FF input synchronizers for asynchronous board I/O. */
	(* ASYNC_REG = "TRUE" *) reg [1:0] uart_rx_sync;
	(* ASYNC_REG = "TRUE" *) reg [3:0] sw_meta;
	(* ASYNC_REG = "TRUE" *) reg [3:0] sw_sync;
	always @(posedge SYSCLK)
	begin
		if (RESET == 1'b0)
		begin
			uart_rx_sync <= 2'b11;
			sw_meta <= 4'b0000;
			sw_sync <= 4'b0000;
		end
		else
		begin
			uart_rx_sync <= {uart_rx_sync[0], uart_rx};
			sw_meta <= sw;
			sw_sync <= sw_meta;
		end
	end

	assign CLK          = clk25;
	assign CLK_IN_PER   = clk25;
	assign RX           = uart_rx_sync[1];
	assign RX2          = 1'b1;
	assign BRDY         = 1'b0;
	assign IRQ_SYSACE   = 1'b0;
	assign SRAMCLK_FB   = 1'b0;
	assign uart_tx      = TX;

	/* Board switches on GPIO low nibble; LEDs on GPIO[15:8] with original tristate polarity. */
	assign GPIO_OUT     = {28'b0, sw_sync};
	assign MDATA_OUT    = 32'b0;
	assign MDATAP_OUT   = 4'b0;
	assign PDATA_OUT    = 16'b0;
	assign led          = (~GPIO_TR[15:8]) & GPIO_IN[15:8];

	

/*****Clocks****************************************************************/

	top_dcm sys(
		.CLKIN_IN(CLK),
		.CLKIN_IBUFG(),
		.CLKPER(CLK_IN_PER_BUF),
		.CLKPER_IN(CLK_IN_PER),
		.LOCKED_OUT(DCMLOCK),
		.MEMCLK(MEMCLK),
		.RESET(RESET),
		.SLOW_FASTN(1'b0),			/* Select System Clock Speed 100 MHZ or 50 MHZ */
		.SLOW_FASTN2(1'b0),			/* Select SRAM Clock Speed 100 MHZ or 50 MHZ */
		.SRAMCLK(SRAMCLK),
		.SRAMCLK_FB_IN(SRAMCLK_FB),
		.SRAMCLK_INT(SRAMCLK_INT),
		.SYSCLK(SYSCLK),
		.TMRCLK(SYSCLKD10),
		.USARTCLK(USARTCLK)
		);
  		
/*****Trusted ISA (Base Design)****************************************************************/

	TISA mips(
		.DCMLOCK(DCMLOCK),	
		.RESET(RESET),		

		.BRAMCLK(MEMCLK),					/* Blockram Clock 50 - 100 MHZ */
		.CLK_EXT(),
		.CLK_IN_PER(CLK_IN_PER_BUF),
		.FLASHCLK(MEMCLK),				/* Flash Memory Interface Clock 50 - 100 MHZ */
		.MEMCLK(MEMCLK),					/* Memory Interface to Data Path Clock 50 - 100 MHZ */
		.MEMCLK2(MEMCLK),					/* Memory Interface to Peripherals Clock 50 - 100 MHZ */
		.SRAMCLK(SRAMCLK_INT),
		.SYSCLK(SYSCLK),
		.TMRCLK(SYSCLKD10),
		.USARTCLK(USARTCLK),

		.BRDY(BRDY),
		.BYTE(BYTE),
		.BYTESEL(BYTESEL),
		.CE_FLASH(CE_FLASH),
		.GPIO_IN(GPIO_IN),
		.GPIO_OUT(GPIO_OUT),
		.GPIO_TR(GPIO_TR),
		.IRQ_SYSACE(IRQ_SYSACE),
		.MADDR_OUT(MADDR_OUT),
		.MDATA_IN(MDATA_IN),
		.MDATA_OUT(MDATA_OUT),
		.MDATA_TR(MDATA_TR),
		.MDATAP_IN(MDATAP_IN), 
		.MDATAP_OUT(MDATAP_OUT), 
		.MDATAP_TR(MDATAP_TR),
		.MODE(MODE),
		.NADVLD(NADVLD),
		.NBW(NBW),
		.NCE_SRAM(NCE_SRAM),
		.NCE_SYSACE(NCE_SYSACE),
		.NOE_MEM(NOE_MEM),
		.NOE_PER(NOE_PER),
		.NRP(NRP),
		.NWE_MEM(NWE_MEM),
		.NWE_PER(NWE_PER),
		.PADDR_OUT(PADDR_OUT),
		.PDATA_IN(PDATA_IN),
		.PDATA_OUT(PDATA_OUT),
		.PDATA_TR(PDATA_TR),
		.RX(RX),
		.SCLK(SCLK),
		.TX(TX),
		.ZZ(ZZ),
		.EFPGA_RESETN(EFPGA_RESETN),
		.EFPGA_SELFWDATA(EFPGA_SELFWDATA),
		.EFPGA_SELFWR(EFPGA_SELFWR),
		
		.ACK_EXT0e(ACK_EXT0e),
		.ADDR_EXT0_OUT(W_ADDR_TISA_BM),
		.BLS_EXT0_IN(W_BLS_BM_TISA),
		.EMPTY_RG_EXT0e(EMPTY_RG_EXT0e),
		.EN_EXT0e(EN_EXT0e),
		.ENEXT_EXT0e(ENEXT_EXT0e),
		.EXC_EXT0e(EXC_EXT0e),
		.EXC_EXT0_IN(W_EXC_BM_TISA),
		.EXCEXT_EXT0e(EXCEXT_EXT0e),
		.EXTADD_EXT0e(EXTADD_EXT0e),
		.EXTNOP_EX_EXT0e(EXTNOP_EX_EXT0e),
		.EXTNOP_MA_EXT0e(EXTNOP_MA_EXT0e),
		.FULL_RG_EXT0e(FULL_RG_EXT0e),
		.GR_EXT0e(GR_EXT0e),
		.HLS_EXT0_IN(W_HLS_BM_TISA), 
		.INSTR_EXT0e(INSTR_EXT0e),
		.INT_EXT0_IN(W_INT_BM_TISA),
		.LDEXT_EXT0e(LDEXT_EXT0e),
		.MADDR_EXT0_IN(W_MADDR_BM_TISA),
		.MDATA_EXT0_IN(W_MDATA_BM_TISA),
		.MDATA_EXT0_OUT(W_MDATA_TISA_BM),
		.MDATAVLD_EXT0_OUT(W_MDATAVLD_TISA_BM),
		.MLOCK_EXT0_IN(W_MLOCK_BM_TISA), 
		.MOE_EXT0_IN(W_MOE_BM_TISA),
		.MWE_EXT0_IN(W_MWE_BM_TISA),
		.OE_EXT0_OUT(W_OE_TISA_BM),
		.PC_EXT0e(PC_EXT0e),
		.PCLK_EXT0e(PCLK_EXT0e),
		.PCNEXT_EXT0e(PCNEXT_EXT0e),
		.PER0_BAT_EN_OUT(W_BAT_EN_TISA_BM),
		.PER0_DNE_IN(W_PER_DNE_BM_TISA),
		.PER0_MSRT_OUT(PER0_MSRT_EXT0e),
		.PER0_MY_ADDR_IN(W_PER_MYADDR_BM_TISA),
		.PER0_PRESENT_IN(W_PRESENT_BM_TISA),
		.PER0_PRIVILEGE_IN(W_PRIVILEGE_BM_TISA),
		.PER0_WANTS_INTR_IN(W_WANT_INTR_BM_TISA),
		.PI_EXT0e(PI_EXT0e),
		.RI_EXT0e(RI_EXT0e),
		.RDREG1_EXT0e(RDREG1_EXT0e),
		.RDREG1DATA_EXT0e(RDREG1DATA_EXT0e),
		.RDREG2_EXT0e(RDREG2_EXT0e),
		.RDREG2DATA_EXT0e(RDREG2DATA_EXT0e),
		.RDREG3_EXT0e(RDREG3_EXT0e),
		.RDREG3DATA_EXT0e(RDREG3DATA_EXT0e),
		.RDREG4_EXT0e(RDREG4_EXT0e),
		.RDREG4DATA_EXT0e(RDREG4DATA_EXT0e),
		.REGRDY_EXT0e(REGRDY_EXT0e),
		.REGWRITE1_EXT0e(REGWRITE1_EXT0e),
		.REGWRITE1_RG_EXT0e(REGWRITE1_RG_EXT0e),
		.REGWRITE2_EXT0e(REGWRITE2_EXT0e),
		.REGWRITE2_RG_EXT0e(REGWRITE2_RG_EXT0e),
		.REMA_EXT0e(REMA_EXT0e),
		.RESET_EXT0e(RESET_EXT0e),
		.REWB_EXT0e(REWB_EXT0e),
		.RNL_EXT0_IN(W_RNL_BM_TISA),
		.WE_EXT0_OUT(W_WE_TISA_BM),
		.WRDATA1_EXT0e(WRDATA1_EXT0e),
		.WRDATA1_RG_EXT0e(WRDATA1_RG_EXT0e),
		.WRDATA2_EXT0e(WRDATA2_EXT0e),
		.WRDATA2_RG_EXT0e(WRDATA2_RG_EXT0e),
		.WRREG1_RG_EXT0e(WRREG1_RG_EXT0e),
		.WRREG2_RG_EXT0e(WRREG2_RG_EXT0e),
		.EXTCLK_EN_EXT0e(EXTCLK_EN_EXT0e),
		.BYTES_EXT0_OUT(MBYTES_EXT0e),
		.fspecial_EXT0e(fspecial_EXT0e)
		);
		
/* Phase B: top-level iobufs replaced by direct board GPIO/UART mapping in MIPSPL_ECP5 */
	
/*****Input Bus Macros****************************************************************/

	/*PC_EXT0e -> PC_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi0bm0 */
assign PC_EXT0i[0] = PC_EXT0e[0];
assign PC_EXT0i[1] = PC_EXT0e[1];
assign PC_EXT0i[2] = PC_EXT0e[2];
assign PC_EXT0i[3] = PC_EXT0e[3];
assign PC_EXT0i[4] = PC_EXT0e[4];
assign PC_EXT0i[5] = PC_EXT0e[5];
assign PC_EXT0i[6] = PC_EXT0e[6];
assign PC_EXT0i[7] = PC_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi0bm1 */
assign PC_EXT0i[8] = PC_EXT0e[8];
assign PC_EXT0i[9] = PC_EXT0e[9];
assign PC_EXT0i[10] = PC_EXT0e[10];
assign PC_EXT0i[11] = PC_EXT0e[11];
assign PC_EXT0i[12] = PC_EXT0e[12];
assign PC_EXT0i[13] = PC_EXT0e[13];
assign PC_EXT0i[14] = PC_EXT0e[14];
assign PC_EXT0i[15] = PC_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi0bm2 */
assign PC_EXT0i[16] = PC_EXT0e[16];
assign PC_EXT0i[17] = PC_EXT0e[17];
assign PC_EXT0i[18] = PC_EXT0e[18];
assign PC_EXT0i[19] = PC_EXT0e[19];
assign PC_EXT0i[20] = PC_EXT0e[20];
assign PC_EXT0i[21] = PC_EXT0e[21];
assign PC_EXT0i[22] = PC_EXT0e[22];
assign PC_EXT0i[23] = PC_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi0bm3 */
assign PC_EXT0i[24] = PC_EXT0e[24];
assign PC_EXT0i[25] = PC_EXT0e[25];
assign PC_EXT0i[26] = PC_EXT0e[26];
assign PC_EXT0i[27] = PC_EXT0e[27];
assign PC_EXT0i[28] = PC_EXT0e[28];
assign PC_EXT0i[29] = PC_EXT0e[29];
assign PC_EXT0i[30] = PC_EXT0e[30];
assign PC_EXT0i[31] = PC_EXT0e[31];

	/*INSTR_EXT0e -> INSTR_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi1bm0 */
assign INSTR_EXT0i[0] = INSTR_EXT0e[0];
assign INSTR_EXT0i[1] = INSTR_EXT0e[1];
assign INSTR_EXT0i[2] = INSTR_EXT0e[2];
assign INSTR_EXT0i[3] = INSTR_EXT0e[3];
assign INSTR_EXT0i[4] = INSTR_EXT0e[4];
assign INSTR_EXT0i[5] = INSTR_EXT0e[5];
assign INSTR_EXT0i[6] = INSTR_EXT0e[6];
assign INSTR_EXT0i[7] = INSTR_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi1bm1 */
assign INSTR_EXT0i[8] = INSTR_EXT0e[8];
assign INSTR_EXT0i[9] = INSTR_EXT0e[9];
assign INSTR_EXT0i[10] = INSTR_EXT0e[10];
assign INSTR_EXT0i[11] = INSTR_EXT0e[11];
assign INSTR_EXT0i[12] = INSTR_EXT0e[12];
assign INSTR_EXT0i[13] = INSTR_EXT0e[13];
assign INSTR_EXT0i[14] = INSTR_EXT0e[14];
assign INSTR_EXT0i[15] = INSTR_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi1bm2 */
assign INSTR_EXT0i[16] = INSTR_EXT0e[16];
assign INSTR_EXT0i[17] = INSTR_EXT0e[17];
assign INSTR_EXT0i[18] = INSTR_EXT0e[18];
assign INSTR_EXT0i[19] = INSTR_EXT0e[19];
assign INSTR_EXT0i[20] = INSTR_EXT0e[20];
assign INSTR_EXT0i[21] = INSTR_EXT0e[21];
assign INSTR_EXT0i[22] = INSTR_EXT0e[22];
assign INSTR_EXT0i[23] = INSTR_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi1bm3 */
assign INSTR_EXT0i[24] = INSTR_EXT0e[24];
assign INSTR_EXT0i[25] = INSTR_EXT0e[25];
assign INSTR_EXT0i[26] = INSTR_EXT0e[26];
assign INSTR_EXT0i[27] = INSTR_EXT0e[27];
assign INSTR_EXT0i[28] = INSTR_EXT0e[28];
assign INSTR_EXT0i[29] = INSTR_EXT0e[29];
assign INSTR_EXT0i[30] = INSTR_EXT0e[30];
assign INSTR_EXT0i[31] = INSTR_EXT0e[31];

	/*RDREG1DATA_EXT0e -> RDREG1DATA_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi2bm0 */
assign RDREG1DATA_EXT0i[0] = RDREG1DATA_EXT0e[0];
assign RDREG1DATA_EXT0i[1] = RDREG1DATA_EXT0e[1];
assign RDREG1DATA_EXT0i[2] = RDREG1DATA_EXT0e[2];
assign RDREG1DATA_EXT0i[3] = RDREG1DATA_EXT0e[3];
assign RDREG1DATA_EXT0i[4] = RDREG1DATA_EXT0e[4];
assign RDREG1DATA_EXT0i[5] = RDREG1DATA_EXT0e[5];
assign RDREG1DATA_EXT0i[6] = RDREG1DATA_EXT0e[6];
assign RDREG1DATA_EXT0i[7] = RDREG1DATA_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi2bm1 */
assign RDREG1DATA_EXT0i[8] = RDREG1DATA_EXT0e[8];
assign RDREG1DATA_EXT0i[9] = RDREG1DATA_EXT0e[9];
assign RDREG1DATA_EXT0i[10] = RDREG1DATA_EXT0e[10];
assign RDREG1DATA_EXT0i[11] = RDREG1DATA_EXT0e[11];
assign RDREG1DATA_EXT0i[12] = RDREG1DATA_EXT0e[12];
assign RDREG1DATA_EXT0i[13] = RDREG1DATA_EXT0e[13];
assign RDREG1DATA_EXT0i[14] = RDREG1DATA_EXT0e[14];
assign RDREG1DATA_EXT0i[15] = RDREG1DATA_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi2bm2 */
assign RDREG1DATA_EXT0i[16] = RDREG1DATA_EXT0e[16];
assign RDREG1DATA_EXT0i[17] = RDREG1DATA_EXT0e[17];
assign RDREG1DATA_EXT0i[18] = RDREG1DATA_EXT0e[18];
assign RDREG1DATA_EXT0i[19] = RDREG1DATA_EXT0e[19];
assign RDREG1DATA_EXT0i[20] = RDREG1DATA_EXT0e[20];
assign RDREG1DATA_EXT0i[21] = RDREG1DATA_EXT0e[21];
assign RDREG1DATA_EXT0i[22] = RDREG1DATA_EXT0e[22];
assign RDREG1DATA_EXT0i[23] = RDREG1DATA_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi2bm3 */
assign RDREG1DATA_EXT0i[24] = RDREG1DATA_EXT0e[24];
assign RDREG1DATA_EXT0i[25] = RDREG1DATA_EXT0e[25];
assign RDREG1DATA_EXT0i[26] = RDREG1DATA_EXT0e[26];
assign RDREG1DATA_EXT0i[27] = RDREG1DATA_EXT0e[27];
assign RDREG1DATA_EXT0i[28] = RDREG1DATA_EXT0e[28];
assign RDREG1DATA_EXT0i[29] = RDREG1DATA_EXT0e[29];
assign RDREG1DATA_EXT0i[30] = RDREG1DATA_EXT0e[30];
assign RDREG1DATA_EXT0i[31] = RDREG1DATA_EXT0e[31];

	/*RDREG2DATA_EXT0e -> RDREG2DATA_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi3bm0 */
assign RDREG2DATA_EXT0i[0] = RDREG2DATA_EXT0e[0];
assign RDREG2DATA_EXT0i[1] = RDREG2DATA_EXT0e[1];
assign RDREG2DATA_EXT0i[2] = RDREG2DATA_EXT0e[2];
assign RDREG2DATA_EXT0i[3] = RDREG2DATA_EXT0e[3];
assign RDREG2DATA_EXT0i[4] = RDREG2DATA_EXT0e[4];
assign RDREG2DATA_EXT0i[5] = RDREG2DATA_EXT0e[5];
assign RDREG2DATA_EXT0i[6] = RDREG2DATA_EXT0e[6];
assign RDREG2DATA_EXT0i[7] = RDREG2DATA_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi3bm1 */
assign RDREG2DATA_EXT0i[8] = RDREG2DATA_EXT0e[8];
assign RDREG2DATA_EXT0i[9] = RDREG2DATA_EXT0e[9];
assign RDREG2DATA_EXT0i[10] = RDREG2DATA_EXT0e[10];
assign RDREG2DATA_EXT0i[11] = RDREG2DATA_EXT0e[11];
assign RDREG2DATA_EXT0i[12] = RDREG2DATA_EXT0e[12];
assign RDREG2DATA_EXT0i[13] = RDREG2DATA_EXT0e[13];
assign RDREG2DATA_EXT0i[14] = RDREG2DATA_EXT0e[14];
assign RDREG2DATA_EXT0i[15] = RDREG2DATA_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi3bm2 */
assign RDREG2DATA_EXT0i[16] = RDREG2DATA_EXT0e[16];
assign RDREG2DATA_EXT0i[17] = RDREG2DATA_EXT0e[17];
assign RDREG2DATA_EXT0i[18] = RDREG2DATA_EXT0e[18];
assign RDREG2DATA_EXT0i[19] = RDREG2DATA_EXT0e[19];
assign RDREG2DATA_EXT0i[20] = RDREG2DATA_EXT0e[20];
assign RDREG2DATA_EXT0i[21] = RDREG2DATA_EXT0e[21];
assign RDREG2DATA_EXT0i[22] = RDREG2DATA_EXT0e[22];
assign RDREG2DATA_EXT0i[23] = RDREG2DATA_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi3bm3 */
assign RDREG2DATA_EXT0i[24] = RDREG2DATA_EXT0e[24];
assign RDREG2DATA_EXT0i[25] = RDREG2DATA_EXT0e[25];
assign RDREG2DATA_EXT0i[26] = RDREG2DATA_EXT0e[26];
assign RDREG2DATA_EXT0i[27] = RDREG2DATA_EXT0e[27];
assign RDREG2DATA_EXT0i[28] = RDREG2DATA_EXT0e[28];
assign RDREG2DATA_EXT0i[29] = RDREG2DATA_EXT0e[29];
assign RDREG2DATA_EXT0i[30] = RDREG2DATA_EXT0e[30];
assign RDREG2DATA_EXT0i[31] = RDREG2DATA_EXT0e[31];

	/*RDREG3DATA_EXT0e -> RDREG3DATA_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi4bm0 */
assign RDREG3DATA_EXT0i[0] = RDREG3DATA_EXT0e[0];
assign RDREG3DATA_EXT0i[1] = RDREG3DATA_EXT0e[1];
assign RDREG3DATA_EXT0i[2] = RDREG3DATA_EXT0e[2];
assign RDREG3DATA_EXT0i[3] = RDREG3DATA_EXT0e[3];
assign RDREG3DATA_EXT0i[4] = RDREG3DATA_EXT0e[4];
assign RDREG3DATA_EXT0i[5] = RDREG3DATA_EXT0e[5];
assign RDREG3DATA_EXT0i[6] = RDREG3DATA_EXT0e[6];
assign RDREG3DATA_EXT0i[7] = RDREG3DATA_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi4bm1 */
assign RDREG3DATA_EXT0i[8] = RDREG3DATA_EXT0e[8];
assign RDREG3DATA_EXT0i[9] = RDREG3DATA_EXT0e[9];
assign RDREG3DATA_EXT0i[10] = RDREG3DATA_EXT0e[10];
assign RDREG3DATA_EXT0i[11] = RDREG3DATA_EXT0e[11];
assign RDREG3DATA_EXT0i[12] = RDREG3DATA_EXT0e[12];
assign RDREG3DATA_EXT0i[13] = RDREG3DATA_EXT0e[13];
assign RDREG3DATA_EXT0i[14] = RDREG3DATA_EXT0e[14];
assign RDREG3DATA_EXT0i[15] = RDREG3DATA_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi4bm2 */
assign RDREG3DATA_EXT0i[16] = RDREG3DATA_EXT0e[16];
assign RDREG3DATA_EXT0i[17] = RDREG3DATA_EXT0e[17];
assign RDREG3DATA_EXT0i[18] = RDREG3DATA_EXT0e[18];
assign RDREG3DATA_EXT0i[19] = RDREG3DATA_EXT0e[19];
assign RDREG3DATA_EXT0i[20] = RDREG3DATA_EXT0e[20];
assign RDREG3DATA_EXT0i[21] = RDREG3DATA_EXT0e[21];
assign RDREG3DATA_EXT0i[22] = RDREG3DATA_EXT0e[22];
assign RDREG3DATA_EXT0i[23] = RDREG3DATA_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi4bm3 */
assign RDREG3DATA_EXT0i[24] = RDREG3DATA_EXT0e[24];
assign RDREG3DATA_EXT0i[25] = RDREG3DATA_EXT0e[25];
assign RDREG3DATA_EXT0i[26] = RDREG3DATA_EXT0e[26];
assign RDREG3DATA_EXT0i[27] = RDREG3DATA_EXT0e[27];
assign RDREG3DATA_EXT0i[28] = RDREG3DATA_EXT0e[28];
assign RDREG3DATA_EXT0i[29] = RDREG3DATA_EXT0e[29];
assign RDREG3DATA_EXT0i[30] = RDREG3DATA_EXT0e[30];
assign RDREG3DATA_EXT0i[31] = RDREG3DATA_EXT0e[31];

	/*RDREG4DATA_EXT0e -> RDREG4DATA_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi5bm0 */
assign RDREG4DATA_EXT0i[0] = RDREG4DATA_EXT0e[0];
assign RDREG4DATA_EXT0i[1] = RDREG4DATA_EXT0e[1];
assign RDREG4DATA_EXT0i[2] = RDREG4DATA_EXT0e[2];
assign RDREG4DATA_EXT0i[3] = RDREG4DATA_EXT0e[3];
assign RDREG4DATA_EXT0i[4] = RDREG4DATA_EXT0e[4];
assign RDREG4DATA_EXT0i[5] = RDREG4DATA_EXT0e[5];
assign RDREG4DATA_EXT0i[6] = RDREG4DATA_EXT0e[6];
assign RDREG4DATA_EXT0i[7] = RDREG4DATA_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi5bm1 */
assign RDREG4DATA_EXT0i[8] = RDREG4DATA_EXT0e[8];
assign RDREG4DATA_EXT0i[9] = RDREG4DATA_EXT0e[9];
assign RDREG4DATA_EXT0i[10] = RDREG4DATA_EXT0e[10];
assign RDREG4DATA_EXT0i[11] = RDREG4DATA_EXT0e[11];
assign RDREG4DATA_EXT0i[12] = RDREG4DATA_EXT0e[12];
assign RDREG4DATA_EXT0i[13] = RDREG4DATA_EXT0e[13];
assign RDREG4DATA_EXT0i[14] = RDREG4DATA_EXT0e[14];
assign RDREG4DATA_EXT0i[15] = RDREG4DATA_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi5bm2 */
assign RDREG4DATA_EXT0i[16] = RDREG4DATA_EXT0e[16];
assign RDREG4DATA_EXT0i[17] = RDREG4DATA_EXT0e[17];
assign RDREG4DATA_EXT0i[18] = RDREG4DATA_EXT0e[18];
assign RDREG4DATA_EXT0i[19] = RDREG4DATA_EXT0e[19];
assign RDREG4DATA_EXT0i[20] = RDREG4DATA_EXT0e[20];
assign RDREG4DATA_EXT0i[21] = RDREG4DATA_EXT0e[21];
assign RDREG4DATA_EXT0i[22] = RDREG4DATA_EXT0e[22];
assign RDREG4DATA_EXT0i[23] = RDREG4DATA_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi5bm3 */
assign RDREG4DATA_EXT0i[24] = RDREG4DATA_EXT0e[24];
assign RDREG4DATA_EXT0i[25] = RDREG4DATA_EXT0e[25];
assign RDREG4DATA_EXT0i[26] = RDREG4DATA_EXT0e[26];
assign RDREG4DATA_EXT0i[27] = RDREG4DATA_EXT0e[27];
assign RDREG4DATA_EXT0i[28] = RDREG4DATA_EXT0e[28];
assign RDREG4DATA_EXT0i[29] = RDREG4DATA_EXT0e[29];
assign RDREG4DATA_EXT0i[30] = RDREG4DATA_EXT0e[30];
assign RDREG4DATA_EXT0i[31] = RDREG4DATA_EXT0e[31];

	/*WRDATA1_RG_EXT0e -> WRDATA1_RG_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi6bm0 */
assign WRDATA1_RG_EXT0i[0] = WRDATA1_RG_EXT0e[0];
assign WRDATA1_RG_EXT0i[1] = WRDATA1_RG_EXT0e[1];
assign WRDATA1_RG_EXT0i[2] = WRDATA1_RG_EXT0e[2];
assign WRDATA1_RG_EXT0i[3] = WRDATA1_RG_EXT0e[3];
assign WRDATA1_RG_EXT0i[4] = WRDATA1_RG_EXT0e[4];
assign WRDATA1_RG_EXT0i[5] = WRDATA1_RG_EXT0e[5];
assign WRDATA1_RG_EXT0i[6] = WRDATA1_RG_EXT0e[6];
assign WRDATA1_RG_EXT0i[7] = WRDATA1_RG_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi6bm1 */
assign WRDATA1_RG_EXT0i[8] = WRDATA1_RG_EXT0e[8];
assign WRDATA1_RG_EXT0i[9] = WRDATA1_RG_EXT0e[9];
assign WRDATA1_RG_EXT0i[10] = WRDATA1_RG_EXT0e[10];
assign WRDATA1_RG_EXT0i[11] = WRDATA1_RG_EXT0e[11];
assign WRDATA1_RG_EXT0i[12] = WRDATA1_RG_EXT0e[12];
assign WRDATA1_RG_EXT0i[13] = WRDATA1_RG_EXT0e[13];
assign WRDATA1_RG_EXT0i[14] = WRDATA1_RG_EXT0e[14];
assign WRDATA1_RG_EXT0i[15] = WRDATA1_RG_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi6bm2 */
assign WRDATA1_RG_EXT0i[16] = WRDATA1_RG_EXT0e[16];
assign WRDATA1_RG_EXT0i[17] = WRDATA1_RG_EXT0e[17];
assign WRDATA1_RG_EXT0i[18] = WRDATA1_RG_EXT0e[18];
assign WRDATA1_RG_EXT0i[19] = WRDATA1_RG_EXT0e[19];
assign WRDATA1_RG_EXT0i[20] = WRDATA1_RG_EXT0e[20];
assign WRDATA1_RG_EXT0i[21] = WRDATA1_RG_EXT0e[21];
assign WRDATA1_RG_EXT0i[22] = WRDATA1_RG_EXT0e[22];
assign WRDATA1_RG_EXT0i[23] = WRDATA1_RG_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi6bm3 */
assign WRDATA1_RG_EXT0i[24] = WRDATA1_RG_EXT0e[24];
assign WRDATA1_RG_EXT0i[25] = WRDATA1_RG_EXT0e[25];
assign WRDATA1_RG_EXT0i[26] = WRDATA1_RG_EXT0e[26];
assign WRDATA1_RG_EXT0i[27] = WRDATA1_RG_EXT0e[27];
assign WRDATA1_RG_EXT0i[28] = WRDATA1_RG_EXT0e[28];
assign WRDATA1_RG_EXT0i[29] = WRDATA1_RG_EXT0e[29];
assign WRDATA1_RG_EXT0i[30] = WRDATA1_RG_EXT0e[30];
assign WRDATA1_RG_EXT0i[31] = WRDATA1_RG_EXT0e[31];

	/*WRDATA2_RG_EXT0e -> WRDATA2_RG_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi7bm0 */
assign WRDATA2_RG_EXT0i[0] = WRDATA2_RG_EXT0e[0];
assign WRDATA2_RG_EXT0i[1] = WRDATA2_RG_EXT0e[1];
assign WRDATA2_RG_EXT0i[2] = WRDATA2_RG_EXT0e[2];
assign WRDATA2_RG_EXT0i[3] = WRDATA2_RG_EXT0e[3];
assign WRDATA2_RG_EXT0i[4] = WRDATA2_RG_EXT0e[4];
assign WRDATA2_RG_EXT0i[5] = WRDATA2_RG_EXT0e[5];
assign WRDATA2_RG_EXT0i[6] = WRDATA2_RG_EXT0e[6];
assign WRDATA2_RG_EXT0i[7] = WRDATA2_RG_EXT0e[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi7bm1 */
assign WRDATA2_RG_EXT0i[8] = WRDATA2_RG_EXT0e[8];
assign WRDATA2_RG_EXT0i[9] = WRDATA2_RG_EXT0e[9];
assign WRDATA2_RG_EXT0i[10] = WRDATA2_RG_EXT0e[10];
assign WRDATA2_RG_EXT0i[11] = WRDATA2_RG_EXT0e[11];
assign WRDATA2_RG_EXT0i[12] = WRDATA2_RG_EXT0e[12];
assign WRDATA2_RG_EXT0i[13] = WRDATA2_RG_EXT0e[13];
assign WRDATA2_RG_EXT0i[14] = WRDATA2_RG_EXT0e[14];
assign WRDATA2_RG_EXT0i[15] = WRDATA2_RG_EXT0e[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi7bm2 */
assign WRDATA2_RG_EXT0i[16] = WRDATA2_RG_EXT0e[16];
assign WRDATA2_RG_EXT0i[17] = WRDATA2_RG_EXT0e[17];
assign WRDATA2_RG_EXT0i[18] = WRDATA2_RG_EXT0e[18];
assign WRDATA2_RG_EXT0i[19] = WRDATA2_RG_EXT0e[19];
assign WRDATA2_RG_EXT0i[20] = WRDATA2_RG_EXT0e[20];
assign WRDATA2_RG_EXT0i[21] = WRDATA2_RG_EXT0e[21];
assign WRDATA2_RG_EXT0i[22] = WRDATA2_RG_EXT0e[22];
assign WRDATA2_RG_EXT0i[23] = WRDATA2_RG_EXT0e[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi7bm3 */
assign WRDATA2_RG_EXT0i[24] = WRDATA2_RG_EXT0e[24];
assign WRDATA2_RG_EXT0i[25] = WRDATA2_RG_EXT0e[25];
assign WRDATA2_RG_EXT0i[26] = WRDATA2_RG_EXT0e[26];
assign WRDATA2_RG_EXT0i[27] = WRDATA2_RG_EXT0e[27];
assign WRDATA2_RG_EXT0i[28] = WRDATA2_RG_EXT0e[28];
assign WRDATA2_RG_EXT0i[29] = WRDATA2_RG_EXT0e[29];
assign WRDATA2_RG_EXT0i[30] = WRDATA2_RG_EXT0e[30];
assign WRDATA2_RG_EXT0i[31] = WRDATA2_RG_EXT0e[31];

	/*WRREG1_RG_EXT0e -> WRREG1_RG_EXT0i*/
	/*REGWRITE1_RG_EXT0e -> REGWRITE1_RG_EXT0i*/
	/*FULL_RG_EXT0e -> FULL_RG_EXT0i*/
	/*EMPTY_RG_EXT0e -> EMPTY_RG_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi8bm0 */
assign WRREG1_RG_EXT0i[0] = WRREG1_RG_EXT0e[0];
assign WRREG1_RG_EXT0i[1] = WRREG1_RG_EXT0e[1];
assign WRREG1_RG_EXT0i[2] = WRREG1_RG_EXT0e[2];
assign WRREG1_RG_EXT0i[3] = WRREG1_RG_EXT0e[3];
assign WRREG1_RG_EXT0i[4] = WRREG1_RG_EXT0e[4];
assign REGWRITE1_RG_EXT0i = REGWRITE1_RG_EXT0e;
assign FULL_RG_EXT0i = FULL_RG_EXT0e;
assign EMPTY_RG_EXT0i = EMPTY_RG_EXT0e;

	/*WRREG2_RG_EXT0e -> WRREG2_RG_EXT0i*/
	/*REGWRITE2_RG_EXT0e -> REGWRITE2_RG_EXT0i*/
	/*REGRDY_EXT0e -> REGRDY_EXT0i*/
	/*EXCEXT_EXT0e -> EXCEXT_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi9bm0 */
assign WRREG2_RG_EXT0i[0] = WRREG2_RG_EXT0e[0];
assign WRREG2_RG_EXT0i[1] = WRREG2_RG_EXT0e[1];
assign WRREG2_RG_EXT0i[2] = WRREG2_RG_EXT0e[2];
assign WRREG2_RG_EXT0i[3] = WRREG2_RG_EXT0e[3];
assign WRREG2_RG_EXT0i[4] = WRREG2_RG_EXT0e[4];
assign REGWRITE2_RG_EXT0i = REGWRITE2_RG_EXT0e;
assign REGRDY_EXT0i = REGRDY_EXT0e;
assign EXCEXT_EXT0i = EXCEXT_EXT0e;

	/*PCLK_EXT0e -> PCLK_EXT0i*/
	/*RESET_EXT0e -> RESET_EXT0i*/
	/*EN_EXT0e -> EN_EXT0i*/
	/*GR_EXT0e -> GR_EXT0i*/
	/*EXTNOP_EX_EXT0e -> EXTNOP_MA_EXT0e*/
	/*EXTNOP_MA_EXT0e -> EXTNOP_MA_EXT0i*/
	/*ENEXT_EXT0e -> ENEXT_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi10bm0 */
assign PCLK_EXT0i = PCLK_EXT0e;
assign RESET_EXT0i = RESET_EXT0e;
assign EN_EXT0i = EN_EXT0e;
assign GR_EXT0i = GR_EXT0e;
assign EXTNOP_EX_EXT0i = EXTNOP_EX_EXT0e;
assign EXTNOP_MA_EXT0i = EXTNOP_MA_EXT0e;
assign ENEXT_EXT0i = ENEXT_EXT0e;
assign LDEXT_EXT0i = LDEXT_EXT0e;

	/*W_MDATA_TISA_BM -> W_MDATA_BM_E */
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi11bm0 */
assign W_MDATA_BM_E[0] = W_MDATA_TISA_BM[0];
assign W_MDATA_BM_E[1] = W_MDATA_TISA_BM[1];
assign W_MDATA_BM_E[2] = W_MDATA_TISA_BM[2];
assign W_MDATA_BM_E[3] = W_MDATA_TISA_BM[3];
assign W_MDATA_BM_E[4] = W_MDATA_TISA_BM[4];
assign W_MDATA_BM_E[5] = W_MDATA_TISA_BM[5];
assign W_MDATA_BM_E[6] = W_MDATA_TISA_BM[6];
assign W_MDATA_BM_E[7] = W_MDATA_TISA_BM[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi11bm1 */
assign W_MDATA_BM_E[8] = W_MDATA_TISA_BM[8];
assign W_MDATA_BM_E[9] = W_MDATA_TISA_BM[9];
assign W_MDATA_BM_E[10] = W_MDATA_TISA_BM[10];
assign W_MDATA_BM_E[11] = W_MDATA_TISA_BM[11];
assign W_MDATA_BM_E[12] = W_MDATA_TISA_BM[12];
assign W_MDATA_BM_E[13] = W_MDATA_TISA_BM[13];
assign W_MDATA_BM_E[14] = W_MDATA_TISA_BM[14];
assign W_MDATA_BM_E[15] = W_MDATA_TISA_BM[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi11bm2 */
assign W_MDATA_BM_E[16] = W_MDATA_TISA_BM[16];
assign W_MDATA_BM_E[17] = W_MDATA_TISA_BM[17];
assign W_MDATA_BM_E[18] = W_MDATA_TISA_BM[18];
assign W_MDATA_BM_E[19] = W_MDATA_TISA_BM[19];
assign W_MDATA_BM_E[20] = W_MDATA_TISA_BM[20];
assign W_MDATA_BM_E[21] = W_MDATA_TISA_BM[21];
assign W_MDATA_BM_E[22] = W_MDATA_TISA_BM[22];
assign W_MDATA_BM_E[23] = W_MDATA_TISA_BM[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi11bm3 */
assign W_MDATA_BM_E[24] = W_MDATA_TISA_BM[24];
assign W_MDATA_BM_E[25] = W_MDATA_TISA_BM[25];
assign W_MDATA_BM_E[26] = W_MDATA_TISA_BM[26];
assign W_MDATA_BM_E[27] = W_MDATA_TISA_BM[27];
assign W_MDATA_BM_E[28] = W_MDATA_TISA_BM[28];
assign W_MDATA_BM_E[29] = W_MDATA_TISA_BM[29];
assign W_MDATA_BM_E[30] = W_MDATA_TISA_BM[30];
assign W_MDATA_BM_E[31] = W_MDATA_TISA_BM[31];

	/*W_ADDR_TISA_BM -> W_ADDR_BM_E*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi12bm0 */
assign W_ADDR_BM_E[0] = W_ADDR_TISA_BM[0];
assign W_ADDR_BM_E[1] = W_ADDR_TISA_BM[1];
assign W_ADDR_BM_E[2] = W_ADDR_TISA_BM[2];
assign W_ADDR_BM_E[3] = W_ADDR_TISA_BM[3];
assign W_ADDR_BM_E[4] = W_ADDR_TISA_BM[4];
assign W_ADDR_BM_E[5] = W_ADDR_TISA_BM[5];
assign W_ADDR_BM_E[6] = W_ADDR_TISA_BM[6];
assign W_ADDR_BM_E[7] = W_ADDR_TISA_BM[7];
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi12bm1 */
assign W_ADDR_BM_E[8] = W_ADDR_TISA_BM[8];
assign W_ADDR_BM_E[9] = W_ADDR_TISA_BM[9];
assign W_ADDR_BM_E[10] = W_ADDR_TISA_BM[10];
assign W_ADDR_BM_E[11] = W_ADDR_TISA_BM[11];
assign W_ADDR_BM_E[12] = W_ADDR_TISA_BM[12];
assign W_ADDR_BM_E[13] = W_ADDR_TISA_BM[13];
assign W_ADDR_BM_E[14] = W_ADDR_TISA_BM[14];
assign W_ADDR_BM_E[15] = W_ADDR_TISA_BM[15];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi12bm2 */
assign W_ADDR_BM_E[16] = W_ADDR_TISA_BM[16];
assign W_ADDR_BM_E[17] = W_ADDR_TISA_BM[17];
assign W_ADDR_BM_E[18] = W_ADDR_TISA_BM[18];
assign W_ADDR_BM_E[19] = W_ADDR_TISA_BM[19];
assign W_ADDR_BM_E[20] = W_ADDR_TISA_BM[20];
assign W_ADDR_BM_E[21] = W_ADDR_TISA_BM[21];
assign W_ADDR_BM_E[22] = W_ADDR_TISA_BM[22];
assign W_ADDR_BM_E[23] = W_ADDR_TISA_BM[23];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi12bm3 */
assign W_ADDR_BM_E[24] = W_ADDR_TISA_BM[24];
assign W_ADDR_BM_E[25] = W_ADDR_TISA_BM[25];
assign W_ADDR_BM_E[26] = W_ADDR_TISA_BM[26];
assign W_ADDR_BM_E[27] = W_ADDR_TISA_BM[27];
assign W_ADDR_BM_E[28] = W_ADDR_TISA_BM[28];
assign W_ADDR_BM_E[29] = W_ADDR_TISA_BM[29];
assign W_ADDR_BM_E[30] = W_ADDR_TISA_BM[30];
assign W_ADDR_BM_E[31] = W_ADDR_TISA_BM[31];

	/*W_MDATAVLD_TISA_BM -> W_MDATAVLD_BM_E*/
	/*W_OE_TISA_BM -> W_OE_BM_E*/
	/*W_WE_TISA_BM -> W_WE_BM_E*/
	/*W_BAT_EN_TISA_BM -> W_BAT_EN_BM_E*/
	/*PER0_MSRT_EXT0e -> PER0_MSRT_EXT0i*/
	/*MBYTES_EXT0e -> MBYTES_EXT0i*/
/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi13bm0 */
assign W_MDATAVLD_BM_E = W_MDATAVLD_TISA_BM;
assign W_OE_BM_E = W_OE_TISA_BM;
assign W_WE_BM_E = W_WE_TISA_BM;
assign W_BAT_EN_BM_E = W_BAT_EN_TISA_BM;
assign PER0_MSRT_EXT0i = PER0_MSRT_EXT0e;
assign EXTCLK_EN_EXT0i = EXTCLK_EN_EXT0e;
assign MBYTES_EXT0i[0] = MBYTES_EXT0e[0];
assign MBYTES_EXT0i[1] = MBYTES_EXT0e[1];

/* Phase B: flattened busmacro_xc4v_r2l_async_narrow bmi13bm1 */
assign RX2_EXT0i = RX2;

/*****Extension 0****************************************************************/

	extension0 ext0(
		.ACK(ACK_EXT0i),
		.BAT_EN_IN(W_BAT_EN_BM_E),
		.BLS_OUT(W_BLS_E_BM),
		.CLK(SYSCLK),
		.DNE_OUT(W_PER_DNE_EXT_BM),
		.EN(EN_EXT0i),
		.ENEXT(ENEXT_EXT0i),
		.EXC(EXC_EXT0i),
		.EXC_OUT(W_EXC_E_BM), 
		.EXCEXT(EXCEXT_EXT0i),
		.EXTADD(EXTADD_EXT0i),
		.EXTNOP_EX(EXTNOP_EX_EXT0i),
		.EXTNOP_MA(EXTNOP_MA_EXT0i),
		.GR(GR_EXT0i),
		.HLS_OUT(W_HLS_E_BM),
		.INSTR(INSTR_EXT0i),
		.INT_OUT(W_INT_E_BM),
		.PC(PC_EXT0i),
		.PCNEXT(PCNEXT_EXT0i),
		.PI(PI_EXT0i),
		.PCLK(PCLK_EXT0i),
		.MADDR_IN(W_ADDR_BM_E),
		.MADDR_OUT(W_MADDR_E_BM),
		.MDATA_IN(W_MDATA_BM_E),
		.MDATA_OUT(W_MDATA_E_BM), 
		.MDATA_VLD_IN(W_MDATAVLD_BM_E),
		.MLOCK_OUT(W_MLOCK_E_BM),
		.MOE_OUT(W_MOE_E_BM),
		.MWE_OUT(W_MWE_E_BM),
		.MY_ADDR_OUT(W_PER_MYADDR_EXT_BM),
		.OE_IN(W_OE_BM_E),
		.PRESENT_OUT(W_PRESENT_E_BM),
		.PRIVILEGE_OUT(W_PRIVILEGE_E_BM),
		.RDREG1(RDREG1_EXT0i),
		.RDREG1DATA(RDREG1DATA_EXT0i),
		.RDREG2(RDREG2_EXT0i),
		.RDREG2DATA(RDREG2DATA_EXT0i),
		.RDREG3(RDREG3_EXT0i),
		.RDREG3DATA(RDREG3DATA_EXT0i),
		.RDREG4DATA(RDREG4DATA_EXT0i),
		.RDREG4(RDREG4_EXT0i),
		.REGRDY(REGRDY_EXT0i),
		.REGFULL(FULL_RG_EXT0i),
		.REGEMPTY(EMPTY_RG_EXT0i),
		.REGWRITE1(REGWRITE1_EXT0i),
		.REGWRITE1_RG(REGWRITE1_RG_EXT0i),
		.REGWRITE2(REGWRITE2_EXT0i),
		.REGWRITE2_RG(REGWRITE2_RG_EXT0i),
		.REMA(REMA_EXT0i),
		.RESET(RESET_EXT0i),
		.REWB(REWB_EXT0i),
		.RI(RI_EXT0i),
		.RNL_OUT(W_RNL_E_BM),
		.WANT_INTR_OUT(W_WANT_INTR_E_BM),
		.WE_IN(W_WE_BM_E),
		.WRREG1_RG(WRREG1_RG_EXT0i),
		.WRREG2_RG(WRREG2_RG_EXT0i),
		.WRDATA1_RG(WRDATA1_RG_EXT0i),
		.WRDATA2_RG(WRDATA2_RG_EXT0i),
		.WRDATA1(WRDATA1_EXT0i),
		.WRDATA2(WRDATA2_EXT0i),
		.SRT(PER0_MSRT_EXT0i),
		.EXTCLK_EN(EXTCLK_EN_EXT0i),
		.LDEXT(LDEXT_EXT0i),
		.BYTES(MBYTES_EXT0i),
		.RX(RX2_EXT0i),
		.TX(TX2_EXT0i),
		.fspecial(fspecial_EXT0i),
		.fab_req_valid(fab_req_valid),
		.fab_req_op(fab_req_op),
		.fab_rs1(fab_rs1),
		.fab_rs2(fab_rs2),
		.fab_resp_done(fab_resp_done),
		.fab_resp_data(fab_resp_data),
		.fab_rst_n(fab_rst_n)
		);
		
/*****Output Bus Macros****************************************************************/

	/*EXTADD_EXT0i -> EXTADD_EXT0e*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo0bm0 */
assign EXTADD_EXT0e[0] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[0]) : 1'b0;
assign EXTADD_EXT0e[1] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[1]) : 1'b0;
assign EXTADD_EXT0e[2] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[2]) : 1'b0;
assign EXTADD_EXT0e[3] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[3]) : 1'b0;
assign EXTADD_EXT0e[4] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[4]) : 1'b0;
assign EXTADD_EXT0e[5] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[5]) : 1'b0;
assign EXTADD_EXT0e[6] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[6]) : 1'b0;
assign EXTADD_EXT0e[7] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[7]) : 1'b0;
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo0bm1 */
assign EXTADD_EXT0e[8] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[8]) : 1'b0;
assign EXTADD_EXT0e[9] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[9]) : 1'b0;
assign EXTADD_EXT0e[10] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[10]) : 1'b0;
assign EXTADD_EXT0e[11] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[11]) : 1'b0;
assign EXTADD_EXT0e[12] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[12]) : 1'b0;
assign EXTADD_EXT0e[13] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[13]) : 1'b0;
assign EXTADD_EXT0e[14] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[14]) : 1'b0;
assign EXTADD_EXT0e[15] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[15]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo0bm2 */
assign EXTADD_EXT0e[16] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[16]) : 1'b0;
assign EXTADD_EXT0e[17] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[17]) : 1'b0;
assign EXTADD_EXT0e[18] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[18]) : 1'b0;
assign EXTADD_EXT0e[19] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[19]) : 1'b0;
assign EXTADD_EXT0e[20] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[20]) : 1'b0;
assign EXTADD_EXT0e[21] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[21]) : 1'b0;
assign EXTADD_EXT0e[22] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[22]) : 1'b0;
assign EXTADD_EXT0e[23] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[23]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo0bm3 */
assign EXTADD_EXT0e[24] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[24]) : 1'b0;
assign EXTADD_EXT0e[25] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[25]) : 1'b0;
assign EXTADD_EXT0e[26] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[26]) : 1'b0;
assign EXTADD_EXT0e[27] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[27]) : 1'b0;
assign EXTADD_EXT0e[28] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[28]) : 1'b0;
assign EXTADD_EXT0e[29] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[29]) : 1'b0;
assign EXTADD_EXT0e[30] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[30]) : 1'b0;
assign EXTADD_EXT0e[31] = (LDEXT_EXT0e) ? (EXTADD_EXT0i[31]) : 1'b0;

	/*WRDATA1_EXT0i -> WRDATA1_EXT0e*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo1bm0 */
assign WRDATA1_EXT0e[0] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[0]) : 1'b0;
assign WRDATA1_EXT0e[1] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[1]) : 1'b0;
assign WRDATA1_EXT0e[2] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[2]) : 1'b0;
assign WRDATA1_EXT0e[3] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[3]) : 1'b0;
assign WRDATA1_EXT0e[4] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[4]) : 1'b0;
assign WRDATA1_EXT0e[5] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[5]) : 1'b0;
assign WRDATA1_EXT0e[6] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[6]) : 1'b0;
assign WRDATA1_EXT0e[7] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[7]) : 1'b0;
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo1bm1 */
assign WRDATA1_EXT0e[8] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[8]) : 1'b0;
assign WRDATA1_EXT0e[9] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[9]) : 1'b0;
assign WRDATA1_EXT0e[10] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[10]) : 1'b0;
assign WRDATA1_EXT0e[11] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[11]) : 1'b0;
assign WRDATA1_EXT0e[12] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[12]) : 1'b0;
assign WRDATA1_EXT0e[13] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[13]) : 1'b0;
assign WRDATA1_EXT0e[14] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[14]) : 1'b0;
assign WRDATA1_EXT0e[15] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[15]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo1bm2 */
assign WRDATA1_EXT0e[16] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[16]) : 1'b0;
assign WRDATA1_EXT0e[17] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[17]) : 1'b0;
assign WRDATA1_EXT0e[18] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[18]) : 1'b0;
assign WRDATA1_EXT0e[19] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[19]) : 1'b0;
assign WRDATA1_EXT0e[20] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[20]) : 1'b0;
assign WRDATA1_EXT0e[21] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[21]) : 1'b0;
assign WRDATA1_EXT0e[22] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[22]) : 1'b0;
assign WRDATA1_EXT0e[23] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[23]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo1bm3 */
assign WRDATA1_EXT0e[24] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[24]) : 1'b0;
assign WRDATA1_EXT0e[25] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[25]) : 1'b0;
assign WRDATA1_EXT0e[26] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[26]) : 1'b0;
assign WRDATA1_EXT0e[27] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[27]) : 1'b0;
assign WRDATA1_EXT0e[28] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[28]) : 1'b0;
assign WRDATA1_EXT0e[29] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[29]) : 1'b0;
assign WRDATA1_EXT0e[30] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[30]) : 1'b0;
assign WRDATA1_EXT0e[31] = (LDEXT_EXT0e) ? (WRDATA1_EXT0i[31]) : 1'b0;

	/*WRDATA2_EXT0i -> WRDATA2_EXT0e*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo2bm0 */
assign WRDATA2_EXT0e[0] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[0]) : 1'b0;
assign WRDATA2_EXT0e[1] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[1]) : 1'b0;
assign WRDATA2_EXT0e[2] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[2]) : 1'b0;
assign WRDATA2_EXT0e[3] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[3]) : 1'b0;
assign WRDATA2_EXT0e[4] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[4]) : 1'b0;
assign WRDATA2_EXT0e[5] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[5]) : 1'b0;
assign WRDATA2_EXT0e[6] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[6]) : 1'b0;
assign WRDATA2_EXT0e[7] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[7]) : 1'b0;
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo2bm1 */
assign WRDATA2_EXT0e[8] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[8]) : 1'b0;
assign WRDATA2_EXT0e[9] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[9]) : 1'b0;
assign WRDATA2_EXT0e[10] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[10]) : 1'b0;
assign WRDATA2_EXT0e[11] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[11]) : 1'b0;
assign WRDATA2_EXT0e[12] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[12]) : 1'b0;
assign WRDATA2_EXT0e[13] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[13]) : 1'b0;
assign WRDATA2_EXT0e[14] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[14]) : 1'b0;
assign WRDATA2_EXT0e[15] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[15]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo2bm2 */
assign WRDATA2_EXT0e[16] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[16]) : 1'b0;
assign WRDATA2_EXT0e[17] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[17]) : 1'b0;
assign WRDATA2_EXT0e[18] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[18]) : 1'b0;
assign WRDATA2_EXT0e[19] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[19]) : 1'b0;
assign WRDATA2_EXT0e[20] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[20]) : 1'b0;
assign WRDATA2_EXT0e[21] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[21]) : 1'b0;
assign WRDATA2_EXT0e[22] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[22]) : 1'b0;
assign WRDATA2_EXT0e[23] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[23]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo2bm3 */
assign WRDATA2_EXT0e[24] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[24]) : 1'b0;
assign WRDATA2_EXT0e[25] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[25]) : 1'b0;
assign WRDATA2_EXT0e[26] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[26]) : 1'b0;
assign WRDATA2_EXT0e[27] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[27]) : 1'b0;
assign WRDATA2_EXT0e[28] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[28]) : 1'b0;
assign WRDATA2_EXT0e[29] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[29]) : 1'b0;
assign WRDATA2_EXT0e[30] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[30]) : 1'b0;
assign WRDATA2_EXT0e[31] = (LDEXT_EXT0e) ? (WRDATA2_EXT0i[31]) : 1'b0;

	/*RDREG1_EXT0i -> RDREG1_EXT0e*/
	/*RI_EXT0i -> RI_EXT0e*/
	/*PI_EXT0i -> PI_EXT0e*/
	/*ACK_EXT0i -> ACK_EXT0e*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo3bm0 */
assign RDREG1_EXT0e[0] = (LDEXT_EXT0e) ? (RDREG1_EXT0i[0]) : 1'b0;
assign RDREG1_EXT0e[1] = (LDEXT_EXT0e) ? (RDREG1_EXT0i[1]) : 1'b0;
assign RDREG1_EXT0e[2] = (LDEXT_EXT0e) ? (RDREG1_EXT0i[2]) : 1'b0;
assign RDREG1_EXT0e[3] = (LDEXT_EXT0e) ? (RDREG1_EXT0i[3]) : 1'b0;
assign RDREG1_EXT0e[4] = (LDEXT_EXT0e) ? (RDREG1_EXT0i[4]) : 1'b0;
assign RI_EXT0e = (LDEXT_EXT0e) ? (RI_EXT0i) : 1'b0;
assign PI_EXT0e = (LDEXT_EXT0e) ? (PI_EXT0i) : 1'b0;
assign ACK_EXT0e = (LDEXT_EXT0e) ? (ACK_EXT0i) : 1'b0;

	/*RDREG2_EXT0i -> RDREG2_EXT0e*/
	/*REMA_EXT0i -> REMA_EXT0e*/
	/*REWB_EXT0i -> REWB_EXT0e*/
	/*REGWRITE1_EXT0i -> REGWRITE1_EXT0e*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo3bm1 */
assign RDREG2_EXT0e[0] = (LDEXT_EXT0e) ? (RDREG2_EXT0i[0]) : 1'b0;
assign RDREG2_EXT0e[1] = (LDEXT_EXT0e) ? (RDREG2_EXT0i[1]) : 1'b0;
assign RDREG2_EXT0e[2] = (LDEXT_EXT0e) ? (RDREG2_EXT0i[2]) : 1'b0;
assign RDREG2_EXT0e[3] = (LDEXT_EXT0e) ? (RDREG2_EXT0i[3]) : 1'b0;
assign RDREG2_EXT0e[4] = (LDEXT_EXT0e) ? (RDREG2_EXT0i[4]) : 1'b0;
assign REMA_EXT0e = (LDEXT_EXT0e) ? (REMA_EXT0i) : 1'b0;
assign REWB_EXT0e = (LDEXT_EXT0e) ? (REWB_EXT0i) : 1'b0;
assign REGWRITE1_EXT0e = (LDEXT_EXT0e) ? (REGWRITE1_EXT0i) : 1'b0;

	/*RDREG3_EXT0i -> RDREG3_EXT0e*/
	/*REGWRITE2_EXT0i -> REGWRITE2_EXT0e*/
	/*EXC_EXT0i -> EXC_EXT0e*/
	/*W_PRESENT_E_BM -> W_PRESENT_BM_TISA*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo3bm2 */
assign RDREG3_EXT0e[0] = (LDEXT_EXT0e) ? (RDREG3_EXT0i[0]) : 1'b0;
assign RDREG3_EXT0e[1] = (LDEXT_EXT0e) ? (RDREG3_EXT0i[1]) : 1'b0;
assign RDREG3_EXT0e[2] = (LDEXT_EXT0e) ? (RDREG3_EXT0i[2]) : 1'b0;
assign RDREG3_EXT0e[3] = (LDEXT_EXT0e) ? (RDREG3_EXT0i[3]) : 1'b0;
assign RDREG3_EXT0e[4] = (LDEXT_EXT0e) ? (RDREG3_EXT0i[4]) : 1'b0;
assign REGWRITE2_EXT0e = (LDEXT_EXT0e) ? (REGWRITE2_EXT0i) : 1'b0;
assign EXC_EXT0e = (LDEXT_EXT0e) ? (EXC_EXT0i) : 1'b0;
assign W_PRESENT_BM_TISA = (EXTCLK_EN_EXT0e) ? (W_PRESENT_E_BM) : 1'b0;

	/*RDREG4_EXT0i -> RDREG4_EXT0e*/
	/*PCNEXT_EXT0i -> PCNEXT_EXT0e*/
	/*W_WANT_INTR_E_BM -> W_WANT_INTR_BM_TISA*/
	/*W_PRIVILEGE_E_BM -> W_PRIVILEGE_BM_TISA*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo3bm3 */
assign RDREG4_EXT0e[0] = (LDEXT_EXT0e) ? (RDREG4_EXT0i[0]) : 1'b0;
assign RDREG4_EXT0e[1] = (LDEXT_EXT0e) ? (RDREG4_EXT0i[1]) : 1'b0;
assign RDREG4_EXT0e[2] = (LDEXT_EXT0e) ? (RDREG4_EXT0i[2]) : 1'b0;
assign RDREG4_EXT0e[3] = (LDEXT_EXT0e) ? (RDREG4_EXT0i[3]) : 1'b0;
assign RDREG4_EXT0e[4] = (LDEXT_EXT0e) ? (RDREG4_EXT0i[4]) : 1'b0;
assign PCNEXT_EXT0e = (LDEXT_EXT0e) ? (PCNEXT_EXT0i) : 1'b0;
assign W_WANT_INTR_BM_TISA = (LDEXT_EXT0e) ? (W_WANT_INTR_E_BM) : 1'b0;
assign W_PRIVILEGE_BM_TISA = (LDEXT_EXT0e) ? (W_PRIVILEGE_E_BM) : 1'b0;

	/*W_MADDR_E_BM -> W_MADDR_BM_TISA*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo4bm0 */
assign W_MADDR_BM_TISA[0] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[0]) : 1'b0;
assign W_MADDR_BM_TISA[1] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[1]) : 1'b0;
assign W_MADDR_BM_TISA[2] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[2]) : 1'b0;
assign W_MADDR_BM_TISA[3] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[3]) : 1'b0;
assign W_MADDR_BM_TISA[4] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[4]) : 1'b0;
assign W_MADDR_BM_TISA[5] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[5]) : 1'b0;
assign W_MADDR_BM_TISA[6] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[6]) : 1'b0;
assign W_MADDR_BM_TISA[7] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[7]) : 1'b0;
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo4bm1 */
assign W_MADDR_BM_TISA[8] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[8]) : 1'b0;
assign W_MADDR_BM_TISA[9] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[9]) : 1'b0;
assign W_MADDR_BM_TISA[10] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[10]) : 1'b0;
assign W_MADDR_BM_TISA[11] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[11]) : 1'b0;
assign W_MADDR_BM_TISA[12] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[12]) : 1'b0;
assign W_MADDR_BM_TISA[13] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[13]) : 1'b0;
assign W_MADDR_BM_TISA[14] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[14]) : 1'b0;
assign W_MADDR_BM_TISA[15] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[15]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo4bm2 */
assign W_MADDR_BM_TISA[16] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[16]) : 1'b0;
assign W_MADDR_BM_TISA[17] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[17]) : 1'b0;
assign W_MADDR_BM_TISA[18] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[18]) : 1'b0;
assign W_MADDR_BM_TISA[19] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[19]) : 1'b0;
assign W_MADDR_BM_TISA[20] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[20]) : 1'b0;
assign W_MADDR_BM_TISA[21] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[21]) : 1'b0;
assign W_MADDR_BM_TISA[22] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[22]) : 1'b0;
assign W_MADDR_BM_TISA[23] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[23]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo4bm3 */
assign W_MADDR_BM_TISA[24] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[24]) : 1'b0;
assign W_MADDR_BM_TISA[25] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[25]) : 1'b0;
assign W_MADDR_BM_TISA[26] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[26]) : 1'b0;
assign W_MADDR_BM_TISA[27] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[27]) : 1'b0;
assign W_MADDR_BM_TISA[28] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[28]) : 1'b0;
assign W_MADDR_BM_TISA[29] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[29]) : 1'b0;
assign W_MADDR_BM_TISA[30] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[30]) : 1'b0;
assign W_MADDR_BM_TISA[31] = (LDEXT_EXT0e) ? (W_MADDR_E_BM[31]) : 1'b0;

	/*W_MDATA_E_BM -> W_MDATA_BM_TISA*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo5bm0 */
assign W_MDATA_BM_TISA[0] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[0]) : 1'b0;
assign W_MDATA_BM_TISA[1] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[1]) : 1'b0;
assign W_MDATA_BM_TISA[2] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[2]) : 1'b0;
assign W_MDATA_BM_TISA[3] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[3]) : 1'b0;
assign W_MDATA_BM_TISA[4] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[4]) : 1'b0;
assign W_MDATA_BM_TISA[5] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[5]) : 1'b0;
assign W_MDATA_BM_TISA[6] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[6]) : 1'b0;
assign W_MDATA_BM_TISA[7] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[7]) : 1'b0;
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo5bm1 */
assign W_MDATA_BM_TISA[8] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[8]) : 1'b0;
assign W_MDATA_BM_TISA[9] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[9]) : 1'b0;
assign W_MDATA_BM_TISA[10] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[10]) : 1'b0;
assign W_MDATA_BM_TISA[11] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[11]) : 1'b0;
assign W_MDATA_BM_TISA[12] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[12]) : 1'b0;
assign W_MDATA_BM_TISA[13] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[13]) : 1'b0;
assign W_MDATA_BM_TISA[14] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[14]) : 1'b0;
assign W_MDATA_BM_TISA[15] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[15]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo5bm2 */
assign W_MDATA_BM_TISA[16] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[16]) : 1'b0;
assign W_MDATA_BM_TISA[17] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[17]) : 1'b0;
assign W_MDATA_BM_TISA[18] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[18]) : 1'b0;
assign W_MDATA_BM_TISA[19] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[19]) : 1'b0;
assign W_MDATA_BM_TISA[20] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[20]) : 1'b0;
assign W_MDATA_BM_TISA[21] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[21]) : 1'b0;
assign W_MDATA_BM_TISA[22] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[22]) : 1'b0;
assign W_MDATA_BM_TISA[23] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[23]) : 1'b0;

/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo5bm3 */
assign W_MDATA_BM_TISA[24] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[24]) : 1'b0;
assign W_MDATA_BM_TISA[25] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[25]) : 1'b0;
assign W_MDATA_BM_TISA[26] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[26]) : 1'b0;
assign W_MDATA_BM_TISA[27] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[27]) : 1'b0;
assign W_MDATA_BM_TISA[28] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[28]) : 1'b0;
assign W_MDATA_BM_TISA[29] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[29]) : 1'b0;
assign W_MDATA_BM_TISA[30] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[30]) : 1'b0;
assign W_MDATA_BM_TISA[31] = (LDEXT_EXT0e) ? (W_MDATA_E_BM[31]) : 1'b0;

	/*W_MOE_E_BM -> W_MOE_BM_TISA*/
	/*W_MWE_E_BM -> W_MWE_BM_TISA*/
	/*W_MLOCK_E_BM -> W_MLOCK_BM_TISA*/
	/*W_RNL_E_BM -> W_RNL_BM_TISA*/
	/*W_BLS_E_BM -> W_BLS_BM_TISA*/
	/*W_HLS_E_BM -> W_HLS_BM_TISA*/
	/*W_EXC_E_BM -> W_EXC_BM_TISA*/
	/*W_INT_E_BM -> W_INT_BM_TISA*/ 
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo6bm0 */
assign W_MOE_BM_TISA = (LDEXT_EXT0e) ? (W_MOE_E_BM) : 1'b0;
assign W_MWE_BM_TISA = (LDEXT_EXT0e) ? (W_MWE_E_BM) : 1'b0;
assign W_MLOCK_BM_TISA = (LDEXT_EXT0e) ? (W_MLOCK_E_BM) : 1'b0;
assign W_RNL_BM_TISA = (LDEXT_EXT0e) ? (W_RNL_E_BM) : 1'b0;
assign W_BLS_BM_TISA = (LDEXT_EXT0e) ? (W_BLS_E_BM) : 1'b0;
assign W_HLS_BM_TISA = (LDEXT_EXT0e) ? (W_HLS_E_BM) : 1'b0;
assign W_EXC_BM_TISA = (LDEXT_EXT0e) ? (W_EXC_E_BM) : 1'b0;
assign W_INT_BM_TISA = (LDEXT_EXT0e) ? (W_INT_E_BM) : 1'b0;

	/*W_PER_DNE_EXT_BM -> W_PER_DNE_BM_TISA*/
	/*W_PER_MYADDR_EXT_BM -> W_PER_MYADDR_BM_TISA*/
	/*fspecial_EXT0i -> fspecial_EXT0e*/
/* Phase B: flattened busmacro_xc4v_l2r_async_enable_narrow bmo6bm1 */
assign W_PER_DNE_BM_TISA = (LDEXT_EXT0e) ? (W_PER_DNE_EXT_BM) : 1'b0;
assign W_PER_MYADDR_BM_TISA = (LDEXT_EXT0e) ? (W_PER_MYADDR_EXT_BM) : 1'b0;
assign TX2 = (LDEXT_EXT0e) ? (TX2_EXT0i) : 1'b0;
assign fspecial_EXT0e = (LDEXT_EXT0e) ? (fspecial_EXT0i) : 1'b0;

/*****FABulous eFPGA fabric (M3)*******************************************************/
/* RAM_IO bus packing: [0] req_valid, [2:1] op, [3] rst_n,
   [35:4] rs1, [67:36] rs2, [95:68] zero (coproc_wrapper pinout). */
assign fab_in_bus = {28'b0, fab_rs2, fab_rs1, fab_rst_n,
                     fab_req_op, fab_req_valid};
assign fab_resp_done = fab_out_d_bus[32];
assign fab_resp_data = fab_out_d_bus[31:0];

eFPGA_top_bridge efpga (
	.A_config_C(),
	.B_config_C(),
	.Config_accessC(),
	.I_top(),
	.O_top(12'b0),
	.T_top(),
	.RAM2FAB_D_I(fab_in_bus),
	.FAB2RAM_D_O(fab_out_d_bus),
	.FAB2RAM_A_O(fab_out_a_bus),
	.FAB2RAM_C_O(fab_out_c_bus),
	.CLK(SYSCLK),
	.resetn(EFPGA_RESETN),
	.SelfWriteStrobe(EFPGA_SELFWR),
	.SelfWriteData(EFPGA_SELFWDATA),
	.Rx(1'b1),
	.ComActive(),
	.ReceiveLED(),
	.s_clk(1'b0),
	.s_data(1'b0)
	);

endmodule
