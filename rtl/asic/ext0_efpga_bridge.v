`timescale 1ns / 1ps
`default_nettype none

// eMIPS extension0 subset bridge for the FABulous 8x8 fabric CFU demo.
// Reserves opcode 6'b011110 (0x1E); funct[1:0] selects the fabric ALU op.
// Uses register read ports 1/2 and register write port 1 through the standard
// extension0 handshake (RI/EN/ACK/GR/REGW* protocol).
module ext0_efpga_bridge(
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
    // Fabric-side CFU request/response interface (from custom top wrapper)
    output reg         fab_req_valid,
    output reg  [1:0]  fab_req_op,
    output reg  [31:0] fab_rs1,
    output reg  [31:0] fab_rs2,
    input  wire        fab_resp_done,
    input  wire [31:0] fab_resp_data,
    output wire        fab_rst_n
);
    localparam [5:0] OP_EFPGA = 6'b011110;

    // FSM states.  The writeback protocol mirrors mmldiv64's main (fall-
    // through) sequence exactly: operands are read through the time-
    // multiplexed register ports while GR is held, the result is written
    // through the register write port once REGRDY asserts (which happens
    // when the pipeline drains far enough, even while EXTSTALL is active),
    // and completion is declared once the write buffer is empty and the
    // CFU bubble has reached MA (EXTNOP_MA).  Because the write commits
    // *during* the stall, consumers that resume with the pipeline read the
    // correct value -- this is what makes mmldiv64's ordering safe.
    localparam [3:0] S_IDLE        = 4'd0;
    localparam [3:0] S_SETREAD     = 4'd1;
    localparam [3:0] S_WAIT_GR     = 4'd2;
    localparam [3:0] S_LATCH       = 4'd3;
    localparam [3:0] S_FAB         = 4'd4;
    localparam [3:0] S_SETWR       = 4'd5;
    localparam [3:0] S_WAIT_RDY    = 4'd6;
    localparam [3:0] S_WR_LOWER    = 4'd8;
    localparam [3:0] S_WAIT_DRAIN  = 4'd9;
    localparam [3:0] S_DONE        = 4'd10;

    reg [1:0]  pclkcnt;
    reg        en_r;
    reg        gr_r;
    reg        regrdy_r;
    reg        regfull_r;
    reg        regempty_r;
    reg        extnop_ma_r;
    reg [31:0] instr_r;
    reg        ri_r;
    reg        ack_r;
    reg        dne_r;
    reg        regwrite1_r;
    reg [31:0] wrdata1_r;
    reg [31:0] result_r;
    reg [4:0]  rs_r;
    reg [4:0]  rt_r;
    reg [4:0]  rd_r;
    reg [1:0]  op_sel_r;
    reg [2:0]  regcount;
    reg [3:0]  state;

    assign RI       = ri_r;
    assign ACK      = ack_r;
    assign DNE_OUT  = dne_r;
    assign fab_rst_n = RESET & LDEXT;

    // Port multiplexing copied from mmldiv64: during the write pulse the
    // write register number rides on read port 1 and port 2 encodes the
    // write-enable flags (see mmldiv64 RDREG1/RDREG2 final assigns).
    assign RDREG1 = (gr_r & regwrite1_r) ? rd_r  :
                    (gr_r)               ? rs_r  :
                                           5'b11111;
    assign RDREG2 = (gr_r) ? rt_r : 5'b11111;
    assign RDREG3 = 5'b00000;
    assign RDREG4 = 5'b00000;
    assign WRDATA1 = (gr_r & regwrite1_r) ? wrdata1_r : 32'hffffffff;
    assign WRDATA2 = 32'hffffffff;

    // EXTADD is consumed by the instruction fetch as the next-PC redirect
    // target whenever TISA is disabled and the extension is enabled
    // (instruction_fetch.v ADDSEL: (~EN_ID & EN_EXT) -> EXTADD), so the
    // extension MUST drive a valid restart address during the whole EN
    // window.  Parking EXTADD at 32'hffffffff instead sends the fetch into
    // peripheral memory and crashes the program -- this was the runaway-PC
    // bug.  The +52 offset copied from mmldiv64 is NOT a pipeline timing
    // constant: it is the byte length of the 13-instruction software block
    // that the mmldiv64 extension replaces.  It works for this CFU subset
    // because tb/tefpga_cfu_s.s replicates that discipline: the shadow
    // zone CFU+4..+48 is padded with idempotent NOPs and the continuation
    // (jr ra) sits exactly at CFU+52.
    reg [31:0] pcx_r;
    wire [31:0] jmpadd = pcx_r + 32'd52;
    assign EXTADD  = (en_r) ? jmpadd : 32'hffffffff;

    assign REGWRITE1 = regwrite1_r;
    assign REGWRITE2 = 1'b0;
    assign REWB      = 1'b0;
    assign REMA      = 1'b0;
    assign PCNEXT    = 1'b0;
    assign PI        = 1'b0;
    assign EXC       = 1'b0;

    // Unused extension0 outputs for the simple CFU subset.
    assign BLS_OUT = 1'b0;
    assign EXC_OUT = 1'b0;
    assign HLS_OUT = 1'b0;
    assign INT_OUT = 1'b0;
    assign MADDR_OUT = 32'b0;
    assign MDATA_OUT = 32'b0;
    assign MLOCK_OUT = 1'b0;
    assign MOE_OUT = 1'b0;
    assign MWE_OUT = 1'b0;
    assign MY_ADDR_OUT = 1'b0;
    assign PRESENT_OUT = 1'b0;
    assign PRIVILEGE_OUT = 1'b0;
    assign RNL_OUT = 1'b0;
    assign WANT_INTR_OUT = 1'b0;
    assign TX = 1'b1;
    assign fspecial = 1'b0;

    // Inputs not needed by the CFU subset (kept for interface compatibility).
    wire _unused_inputs = &{1'b0, BAT_EN_IN, BYTES, ENEXT, EXTNOP_EX,
                            MADDR_IN, MDATA_IN, MDATA_VLD_IN, OE_IN,
                            REGWRITE1_RG, REGWRITE2_RG, SRT, WE_IN,
                            WRDATA1_RG, WRDATA2_RG, WRREG1_RG, WRREG2_RG, RX,
                            RDREG3DATA, RDREG4DATA};

    always @(posedge CLK) begin
        pclkcnt <= {pclkcnt[0], PCLK};
    end

    // Interface input registration, mirrors mmldiv64_id / mmldiv64_toex.
    always @(posedge CLK) begin
        if (!RESET) begin
            en_r        <= 1'b0;
            gr_r        <= 1'b0;
            regrdy_r    <= 1'b0;
            regfull_r   <= 1'b0;
            regempty_r  <= 1'b0;
            extnop_ma_r <= 1'b0;
            instr_r     <= 32'b0;
            ri_r        <= 1'b1;
        end else begin
            en_r        <= EN;
            gr_r        <= GR;
            regrdy_r    <= REGRDY;
            regfull_r   <= REGFULL;
            regempty_r  <= REGEMPTY;
            extnop_ma_r <= EXTNOP_MA;
            instr_r     <= INSTR;
            // mmldiv64: RI is registered decode of the previous-cycle INSTR.
            ri_r        <= (instr_r[31:26] == OP_EFPGA) ? 1'b0 : 1'b1;
        end
    end

    // ACK protocol copied 1:1 from mmldiv64_ex.
    always @(posedge CLK) begin
        if (!RESET) begin
            ack_r <= 1'b0;
        end else if (EXCEXT) begin
            ack_r <= 1'b0;
        end else if (ack_r && dne_r && (pclkcnt == 2'b01)) begin
            ack_r <= 1'b0;
        end else if (!dne_r && !ack_r) begin
            ack_r <= 1'b1;
        end
    end

    // Main CFU execution FSM.
    always @(posedge CLK) begin
        if (!RESET) begin
            state         <= S_IDLE;
            dne_r         <= 1'b1;
            regwrite1_r   <= 1'b0;
            wrdata1_r     <= 32'b0;
            result_r      <= 32'b0;
            pcx_r         <= 32'b0;
            rs_r          <= 5'b0;
            rt_r          <= 5'b0;
            rd_r          <= 5'b0;
            op_sel_r      <= 2'b0;
            regcount      <= 3'b0;
            fab_req_valid <= 1'b0;
            fab_req_op    <= 2'b0;
            fab_rs1       <= 32'b0;
            fab_rs2       <= 32'b0;
        end else if (EXCEXT) begin
            state         <= S_IDLE;
            dne_r         <= 1'b1;
            regwrite1_r   <= 1'b0;
            fab_req_valid <= 1'b0;
        end else begin
            fab_req_valid <= 1'b0;
            case (state)
                S_IDLE: begin
                    regwrite1_r <= 1'b0;
                    if (en_r && (instr_r[31:26] == OP_EFPGA)) begin
                        // Start execution, mirrors mmldiv64 state 00000->00001.
                        state <= S_SETREAD;
                    end
                end
                S_SETREAD: begin
                    // mmldiv64 state 00001: drop DNE, capture operand regs.
                    dne_r    <= 1'b0;
                    rs_r     <= instr_r[25:21];
                    rt_r     <= instr_r[20:16];
                    rd_r     <= instr_r[15:11];
                    op_sel_r <= instr_r[1:0];
                    pcx_r    <= PC;
                    regcount <= 3'b0;
                    state    <= S_WAIT_GR;
                end
                S_WAIT_GR: begin
                    // mmldiv64 state 00010: wait for pipeline resources and
                    // the register-file read latency.
                    if (gr_r) begin
                        if (regcount == 3'd5) begin
                            state <= S_LATCH;
                        end else begin
                            regcount <= regcount + 3'd1;
                        end
                    end
                end
                S_LATCH: begin
                    // mmldiv64 state 00011: latch operand data.
                    fab_rs1       <= RDREG1DATA;
                    fab_rs2       <= RDREG2DATA;
                    fab_req_op    <= op_sel_r;
                    fab_req_valid <= 1'b1;
                    state         <= S_FAB;
                end
                S_FAB: begin
                    if (fab_resp_done) begin
                        result_r <= fab_resp_data;
                        state    <= S_SETWR;
                    end
                end
                S_SETWR: begin
                    // mmldiv64 state 01101: set up the write data ahead of
                    // the write-enable pulse.
                    wrdata1_r <= result_r;
                    state     <= S_WAIT_RDY;
                end
                S_WAIT_RDY: begin
                    // mmldiv64 state 01011/01110: wait for the write buffer
                    // ready, then raise the write enable for exactly ONE
                    // clock.  registerfile4 pushes a FIFO entry on every
                    // clock with REGRDY & REGWRITE*, so holding it high for
                    // two clocks enqueues a duplicate write (observed as
                    // double WRCOMMIT in the differential traces).
                    if (gr_r && regrdy_r && !regfull_r) begin
                        regwrite1_r <= 1'b1;
                        state       <= S_WR_LOWER;
                    end
                end
                S_WR_LOWER: begin
                    // mmldiv64 state 01111: lower regwrite.
                    regwrite1_r <= 1'b0;
                    state       <= S_WAIT_DRAIN;
                end
                S_WAIT_DRAIN: begin
                    // mmldiv64 state 10000: completion only once the write
                    // buffer is empty and the CFU bubble reached MA.
                    if (gr_r && regempty_r && extnop_ma_r) begin
                        dne_r <= 1'b1;
                        state <= S_DONE;
                    end
                end
                S_DONE: begin
                    // mmldiv64 state 10001: wait for the instruction to pipe
                    // out (EN drops) before returning to idle.
                    if (!en_r) begin
                        state <= S_IDLE;
                    end
                end
                default: begin
                    state <= S_IDLE;
                end
            endcase
        end
    end
endmodule
`resetall
