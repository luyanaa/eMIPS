`default_nettype none
(* blackbox *)
module RM_IHPSG13_2P_256x32_c2_bm_bist (
    input  A_CLK, A_MEN, A_WEN, A_REN,
    input  [7:0] A_ADDR,
    input  [31:0] A_DIN,
    input  A_DLY,
    output [31:0] A_DOUT,
    input  [31:0] A_BM,
    input  A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN, A_BIST_REN,
    input  [7:0] A_BIST_ADDR,
    input  [31:0] A_BIST_DIN, A_BIST_BM,
    input  B_CLK, B_MEN, B_WEN, B_REN,
    input  [7:0] B_ADDR,
    input  [31:0] B_DIN,
    input  B_DLY,
    output [31:0] B_DOUT,
    input  [31:0] B_BM,
    input  B_BIST_CLK, B_BIST_EN, B_BIST_MEN, B_BIST_WEN, B_BIST_REN,
    input  [7:0] B_BIST_ADDR,
    input  [31:0] B_BIST_DIN, B_BIST_BM
);
endmodule

module fabulous_sram_macro(
    input  wire        clk0, csb0, web0,
    input  wire [3:0]  wmask0,
    input  wire [7:0]  addr0,
    input  wire [31:0] din0,
    output wire [31:0] dout0,
    input  wire        clk1, csb1,
    input  wire [7:0]  addr1,
    output wire [31:0] dout1
);
    wire [31:0] bm = {{8{wmask0[3]}}, {8{wmask0[2]}}, {8{wmask0[1]}}, {8{wmask0[0]}}};
    RM_IHPSG13_2P_256x32_c2_bm_bist u_macro (
        .A_CLK(clk0), .A_MEN(~csb0), .A_WEN(~web0), .A_REN(1'b0),
        .A_ADDR(addr0), .A_DIN(din0), .A_DLY(1'b1), .A_DOUT(dout0), .A_BM(bm),
        .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0),
        .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0), .A_BIST_ADDR(8'b0),
        .A_BIST_DIN(32'b0), .A_BIST_BM(32'b0),
        .B_CLK(clk1), .B_MEN(~csb1), .B_WEN(1'b0), .B_REN(1'b1),
        .B_ADDR(addr1), .B_DIN(32'b0), .B_DLY(1'b1), .B_DOUT(dout1), .B_BM(32'b0),
        .B_BIST_CLK(1'b0), .B_BIST_EN(1'b0), .B_BIST_MEN(1'b0),
        .B_BIST_WEN(1'b0), .B_BIST_REN(1'b0), .B_BIST_ADDR(8'b0),
        .B_BIST_DIN(32'b0), .B_BIST_BM(32'b0)
    );
endmodule
`resetall
