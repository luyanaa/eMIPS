`default_nettype none

// Repo-local behavioural model of the FABulous 1RW1R SRAM port adapter.
//
// This is only for RTL simulation of Fabric/BlockRAM_1KB.v when the PDK
// macro wrappers (wrappers/sram_macro_*.v) are not being synthesized.  It is
// NOT a foundry SRAM macro model; use the real PDK Verilog/LEF/LIB/GDS views
// for physical implementation and timing sign-off.
module fabulous_sram_macro (
    input  wire        clk0,
    input  wire        csb0,
    input  wire        web0,
    input  wire [3:0]  wmask0,
    input  wire [7:0]  addr0,
    input  wire [31:0] din0,
    output wire [31:0] dout0,
    input  wire        clk1,
    input  wire        csb1,
    input  wire [7:0]  addr1,
    output wire [31:0] dout1
);
    reg [31:0] mem [0:255];
    reg [31:0] dout0_r;
    reg [31:0] dout1_r;
    integer i;

    initial begin
        dout0_r = 32'b0;
        dout1_r = 32'b0;
        for (i = 0; i < 256; i = i + 1)
            mem[i] = 32'b0;
    end

    // Port 0: read/write with active-low chip select and write enable;
    // wmask0 is byte write mask (bit 0 = bits [7:0]).
    always @(posedge clk0) begin
        if (!csb0 && !web0) begin
            if (wmask0[0]) mem[addr0][7:0]   <= din0[7:0];
            if (wmask0[1]) mem[addr0][15:8]  <= din0[15:8];
            if (wmask0[2]) mem[addr0][23:16] <= din0[23:16];
            if (wmask0[3]) mem[addr0][31:24] <= din0[31:24];
        end else if (!csb0 && web0) begin
            dout0_r <= mem[addr0];
        end
    end

    // Port 1: synchronous read when active-low chip select is asserted.
    always @(posedge clk1) begin
        if (!csb1)
            dout1_r <= mem[addr1];
    end

    assign dout0 = dout0_r;
    assign dout1 = dout1_r;
endmodule

`resetall
