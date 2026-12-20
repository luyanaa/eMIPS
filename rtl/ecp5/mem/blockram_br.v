`timescale 1ns / 1ps
// Phase B ECP5 boot/PMT block RAM: 128 x 32 initialized from bram2.hex.
module blockram_br(
    input  [6:0]  addr,
    input         clk,
    input  [31:0] din,
    output [31:0] dout,
    input         we
);
    bram_wrap #(
        .ADDR_WIDTH (7),
        .DATA_WIDTH (32),
        .BYTE_WIDTH (4),
        .INIT_FILE  ("sim/models/bram2.hex")
    ) u_rom (
        .clk  (clk),
        .ce   (1'b1),
        .we   (we),
        .bwe  ({4{we}}),
        .addr (addr),
        .din  (din),
        .dout (dout)
    );
endmodule
