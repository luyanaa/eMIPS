`timescale 1ns / 1ps

// ASIC SRAM macro wrapper.
//
// Logical side: active-high chip enable / write enable / byte write enables,
// single-port synchronous memory, 1-cycle read latency.
//
// Inside this wrapper is a macro-pin behavioral model (sram_macro_model) with
// the usual foundry-macro convention: active-low CEN/WEN/BWEN and synchronous
// macro pins A/D/Q.  In an ASIC flow, replace the `sram_macro_model` instance
// with the generated PDK macro (same pin polarity and matching geometry), for
// example a sky130_sram_macros / OpenRAM / IHP SG13G2 SRAM macro.  All other
// RTL sees only the clean wrapper interface above.
module sram_macro_wrap #(
    parameter integer ADDR_WIDTH = 22,
    parameter integer DATA_WIDTH = 32,
    parameter integer BYTE_WIDTH = DATA_WIDTH / 8,
    parameter         INIT_FILE  = ""
)(
    input  wire                    clk,
    input  wire                    ce,     // chip enable, active high
    input  wire                    we,     // write enable, active high
    input  wire [BYTE_WIDTH-1:0]   bwe,    // byte write enable, active high
    input  wire [ADDR_WIDTH-1:0]   addr,
    input  wire [DATA_WIDTH-1:0]   din,
    output wire [DATA_WIDTH-1:0]   dout
);
    wire                    macro_cen_n;
    wire                    macro_wen_n;
    wire [BYTE_WIDTH-1:0]   macro_bwen_n;
    wire [DATA_WIDTH-1:0]   macro_q;

    assign macro_cen_n  = ~ce;
    assign macro_wen_n  = ~we;
    assign macro_bwen_n = ~bwe;

    // Swap this instance for the PDK SRAM macro in an ASIC implementation.
    sram_macro_model #(
        .ADDR_WIDTH (ADDR_WIDTH),
        .DATA_WIDTH (DATA_WIDTH),
        .BYTE_WIDTH (BYTE_WIDTH),
        .INIT_FILE  (INIT_FILE)
    ) u_macro (
        .clk    (clk),
        .cen_n  (macro_cen_n),
        .wen_n  (macro_wen_n),
        .bwen_n (macro_bwen_n),
        .a      (addr),
        .d      (din),
        .q      (macro_q)
    );

    assign dout = macro_q;
endmodule


// Behavioral stand-in for a synchronous single-port SRAM hard macro.
// Port names/polarity follow the conventional ASIC macro pinout:
//   CEN  chip enable (active low)
//   WEN  write enable (active low)
//   BWEN byte write enable (active low, per byte)
//   A    word address
//   D    write data
//   Q    registered read data (available after the rising clock edge)
module sram_macro_model #(
    parameter integer ADDR_WIDTH = 22,
    parameter integer DATA_WIDTH = 32,
    parameter integer BYTE_WIDTH = DATA_WIDTH / 8,
    parameter         INIT_FILE  = ""
)(
    input  wire                    clk,
    input  wire                    cen_n,
    input  wire                    wen_n,
    input  wire [BYTE_WIDTH-1:0]   bwen_n,
    input  wire [ADDR_WIDTH-1:0]   a,
    input  wire [DATA_WIDTH-1:0]   d,
    output reg  [DATA_WIDTH-1:0]   q
);
    localparam integer DEPTH = (1 << ADDR_WIDTH);

    reg [DATA_WIDTH-1:0] mem [0:DEPTH-1];
    integer i;

    initial begin
        if (INIT_FILE != "")
            $readmemh(INIT_FILE, mem);
    end

    always @(posedge clk) begin
        if (!cen_n) begin
            if (!wen_n) begin
                for (i = 0; i < BYTE_WIDTH; i = i + 1) begin
                    if (!bwen_n[i])
                        mem[a][8*i +: 8] <= d[8*i +: 8];
                end
            end else begin
                q <= mem[a];
            end
        end
    end
endmodule
