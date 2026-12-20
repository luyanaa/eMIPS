`timescale 1ns / 1ps

// Behavioral replacement for the missing CoreGen wrregfifo_fg (84-bit in ->
// 42-bit out, synchronous).  The original fifo_ICE.v model had incorrect
// combinational dout/pointer timing for the asymmetric-width read (it skipped
// the first word and returned uninitialized entries), which broke extension
// register writes through registerfile4.  This model implements standard
// FIFO semantics expected by registerfile4:
//   * one wr_en writes two 42-bit words: din[83:42] first, din[41:0] second;
//   * rd_en pops one 42-bit word with registered dout (available next cycle);
//   * empty/full flags are based on occupancy (32 narrow words = 16 writes).
module fifo(din, rd_clk, rd_en, rst, wr_clk, wr_en, dout, empty, full);
    input         rd_clk, rd_en, rst, wr_clk, wr_en;
    input  [83:0] din;
    output        empty, full;
    output [41:0] dout;

    reg [41:0] buffer [0:31];
    reg [4:0]  wrptr;
    reg [4:0]  rdptr;
    reg [5:0]  count;
    reg [41:0] dout_r;
    integer i;

    assign empty = (count == 6'd0);
    assign full  = (count > 6'd30); // need 2 free entries for next write
    assign dout  = dout_r;

    // Both clocks are tied to CLK in registerfile4; implement synchronous FIFO
    // on wr_clk and use rd_en there as well.
    always @(posedge wr_clk) begin
        if (rst) begin
            wrptr  <= 5'd0;
            rdptr  <= 5'd0;
            count  <= 6'd0;
            dout_r <= 42'b0;
            for (i = 0; i < 32; i = i + 1)
                buffer[i] <= 42'b0;
        end else begin
            // Read-first when read and write coincide on the same edge.
            if (rd_en && (count != 6'd0)) begin
                dout_r <= buffer[rdptr];
                rdptr  <= rdptr + 5'd1;
            end
            if (wr_en && (count <= 6'd30)) begin
                buffer[wrptr]        <= din[83:42];
                buffer[wrptr + 5'd1] <= din[41:0];
                wrptr <= wrptr + 5'd2;
            end
            case ({wr_en && (count <= 6'd30), rd_en && (count != 6'd0)})
                2'b10:   count <= count + 6'd2;
                2'b01:   count <= count - 6'd1;
                2'b11:   count <= count + 6'd1;
                default: count <= count;
            endcase
        end
    end
endmodule
