`timescale 1ns/1ps

// Self-checking unit test for both SRAM wrappers:
//   sram_macro_wrap (ASIC macro wrapper / behavioral macro model)
//   bram_wrap       (FPGA block-RAM wrapper)
module tb_mem_wrap;
    localparam integer AW = 8;
    localparam integer DW = 32;

    reg clk = 1'b0;
    reg ce = 1'b0;
    reg we = 1'b0;
    reg [3:0] bwe = 4'b0;
    reg [AW-1:0] addr = {AW{1'b0}};
    reg [DW-1:0] din = {DW{1'b0}};
    wire [DW-1:0] dout_macro;
    wire [DW-1:0] dout_bram;

    always #5 clk = ~clk;

    sram_macro_wrap #(
        .ADDR_WIDTH(AW), .DATA_WIDTH(DW)
    ) u_macro (
        .clk(clk), .ce(ce), .we(we), .bwe(bwe),
        .addr(addr), .din(din), .dout(dout_macro)
    );

    bram_wrap #(
        .ADDR_WIDTH(AW), .DATA_WIDTH(DW)
    ) u_bram (
        .clk(clk), .ce(ce), .we(we), .bwe(bwe),
        .addr(addr), .din(din), .dout(dout_bram)
    );

    integer errors = 0;

    task write_word(input [AW-1:0] a, input [DW-1:0] d, input [3:0] be);
        begin
            @(negedge clk);
            ce = 1'b1; we = 1'b1; bwe = be; addr = a; din = d;
            @(posedge clk);
            @(negedge clk);
            ce = 1'b0; we = 1'b0; bwe = 4'b0;
        end
    endtask

    task read_word(input [AW-1:0] a, output [DW-1:0] dm, output [DW-1:0] db);
        begin
            @(negedge clk);
            ce = 1'b1; we = 1'b0; bwe = 4'b0; addr = a;
            @(posedge clk);
            @(negedge clk);
            ce = 1'b0;
            dm = dout_macro;
            db = dout_bram;
        end
    endtask

    reg [DW-1:0] dm, db;
    initial begin
        write_word(8'h12, 32'hdeadbeef, 4'b1111);
        read_word(8'h12, dm, db);
        if (dm !== 32'hdeadbeef || db !== 32'hdeadbeef) begin
            $display("FAIL word write/read: macro=%h bram=%h", dm, db);
            errors = errors + 1;
        end else $display("PASS word write/read: %h", dm);

        write_word(8'h12, 32'h11223344, 4'b0010); // byte 1 only
        read_word(8'h12, dm, db);
        if (dm !== 32'hdead33ef || db !== 32'hdead33ef) begin
            $display("FAIL byte write: macro=%h bram=%h", dm, db);
            errors = errors + 1;
        end else $display("PASS byte write: %h", dm);

        write_word(8'h12, 32'h55667788, 4'b1001); // bytes 0 and 3
        read_word(8'h12, dm, db);
        if (dm !== 32'h55ad3388 || db !== 32'h55ad3388) begin
            $display("FAIL multi-byte write: macro=%h bram=%h", dm, db);
            errors = errors + 1;
        end else $display("PASS multi-byte write: %h", dm);

        if (errors == 0)
            $display("PASS: both SRAM wrappers behave identically");
        else
            $display("FAIL: %0d errors", errors);
        $finish;
    end
endmodule
