`timescale 1ns / 1ps
`default_nettype none

// RTL smoke test for Fabric/BlockRAM_1KB.v with wrappers/sram_macro_behav.v.
// Run from repo root:
//   iverilog -g2012 -o /tmp/blockram_tb.vvp \
//     rtl/asic/fabulous/Fabric/BlockRAM_1KB.v \
//     rtl/asic/fabulous/wrappers/sram_macro_behav.v \
//     rtl/asic/fabulous/Test/blockram_1kb_tb.v
//   vvp /tmp/blockram_tb.vvp
module blockram_1kb_tb;
    reg clk = 1'b0;
    reg [7:0] rd_addr = 8'h00;
    reg [7:0] wr_addr = 8'h00;
    wire [31:0] rd_data;
    reg [31:0] wr_data = 32'h0;
    reg [5:0] C = 6'b0;

    always #5 clk = ~clk;

    BlockRAM_1KB dut (
        .clk(clk),
        .rd_addr(rd_addr),
        .rd_data(rd_data),
        .wr_addr(wr_addr),
        .wr_data(wr_data),
        .C0(C[0]), .C1(C[1]), .C2(C[2]), .C3(C[3]), .C4(C[4]), .C5(C[5])
    );

    task automatic write_full(input [7:0] addr, input [31:0] data);
        begin
            C = 6'b0;
            wr_addr = addr;
            wr_data = data | 32'h0010_0000; // bit 20 = dynamic write enable
            @(posedge clk);
            #1;
            wr_data = 32'h0;                // disable writes
        end
    endtask

    initial begin
        // Full 32-bit write/read (32-bit port configuration, C0=C1=0).
        write_full(8'h05, 32'h0010_1234);
        rd_addr = 8'h05;
        repeat (2) @(posedge clk);
        #1;
        if (rd_data !== 32'h0010_1234)
            $fatal(1, "full write/read mismatch: got %h", rd_data);

        // Byte-masked write: C={C0,C1}=2'b10 selects 8-bit write-port mode;
        // wr_data[17:16]=0 selects byte 0 (wmask=4'b0001).
        C = 6'b000001;
        wr_addr = 8'h05;
        wr_data = 32'h0000_00aa | 32'h0010_0000;
        @(posedge clk);
        #1;
        wr_data = 32'h0;
        repeat (2) @(posedge clk);
        #1;
        if (rd_data !== 32'h0010_12aa)
            $fatal(1, "byte-masked write mismatch: got %h", rd_data);

        $display("BLOCKRAM_1KB SIM PASS");
        $finish;
    end
endmodule

`resetall
