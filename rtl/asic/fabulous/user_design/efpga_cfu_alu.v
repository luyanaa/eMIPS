`timescale 1ns / 1ps
`default_nettype none

// Tiny user design placed in the 8x8 FABulous fabric for the eMIPS M3
// bridge demonstration.  The request interface is a single-cycle valid pulse
// from ext0_efpga_bridge through re-exposed RAM_IO pass-through channels:
//   op 0: rs1 + rs2, op 1: rs1 ^ rs2, op 2: rs1 & rs2, op 3: rs1 | rs2.
// result is registered and resp_done is asserted for one cycle.
module efpga_cfu_alu (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        req_valid,
    input  wire [1:0]  req_op,
    input  wire [31:0] rs1,
    input  wire [31:0] rs2,
    output reg  [31:0] result,
    output reg         resp_done
);
    always @(posedge clk) begin
        if (!rst_n) begin
            result    <= 32'b0;
            resp_done <= 1'b0;
        end else begin
            resp_done <= 1'b0;
            if (req_valid) begin
                case (req_op)
                    2'd0: result <= rs1 + rs2;
                    2'd1: result <= rs1 ^ rs2;
                    2'd2: result <= rs1 & rs2;
                    2'd3: result <= rs1 | rs2;
                endcase
                resp_done <= 1'b1;
            end
        end
    end
endmodule
`resetall
