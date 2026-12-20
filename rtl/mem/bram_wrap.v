`timescale 1ns / 1ps

// FPGA block-RAM wrapper.
//
// Same logical interface as sram_macro_wrap: active-high chip enable / write
// enable / byte write enables, single-port synchronous memory, 1-cycle read
// latency.  The RAM array is written in the style that synthesis tools infer
// as block RAM (Vivado: RAMB18/RAMB36 with ram_style="block"; Yosys/ECP5:
// DP16KD via memory_libmap).  INIT_FILE can point to a $readmemh image (used
// for simulation and FPGA bitstream initialization).
module bram_wrap #(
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
    output reg  [DATA_WIDTH-1:0]   dout
);
    localparam integer DEPTH = (1 << ADDR_WIDTH);

    (* ram_style = "block" *) reg [DATA_WIDTH-1:0] mem [0:DEPTH-1];
    integer i;

    initial begin
        if (INIT_FILE != "")
            $readmemh(INIT_FILE, mem);
    end

    always @(posedge clk) begin
        if (ce) begin
            if (we) begin
                for (i = 0; i < BYTE_WIDTH; i = i + 1) begin
                    if (bwe[i])
                        mem[addr][8*i +: 8] <= din[8*i +: 8];
                end
            end else begin
                dout <= mem[addr];
            end
        end
    end
endmodule
