`timescale 1ns / 1ps

// Behavioral stand-in for the missing Xilinx CoreGen blockram_br.
// 128 x 32, single clock, write enable.  Contents are loaded from
// sim/models/bram2.hex, which is regenerated on demand from the bram2.s
// bootloader source by mmchain (see sim/ensure_boot_hex.sh) and is
// byte-identical to the original prebuilt boot ROM.
module blockram_br(
    input  [6:0]  addr,
    input         clk,
    input  [31:0] din,
    output reg [31:0] dout,
    input         we
);
    reg [31:0] mem [0:127];
    integer i;

    initial begin
        for (i = 0; i < 128; i = i + 1)
            mem[i] = 32'h0000_0000;
        $readmemh("sim/models/bram2.hex", mem);
    end

    always @(posedge clk) begin
        if (we)
            mem[addr] <= din;
        dout <= mem[addr];
    end
endmodule
