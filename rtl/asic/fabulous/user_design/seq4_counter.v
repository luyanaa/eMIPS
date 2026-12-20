`default_nettype none
module seq4_counter (
    input  wire       clk,
    input  wire [3:0] io_in,
    output wire [3:0] io_out,
    output wire [3:0] io_oeb
);
    wire rst = io_in[0];
    wire en  = io_in[1];
    reg  [3:0] ctr;

    always @(posedge clk)
        if (en)
            if (rst) ctr <= 4'd0;
            else     ctr <= ctr + 4'd1;
        else
            ctr <= ctr;

    assign io_out = ctr;
    assign io_oeb = 4'b0001;
endmodule
`resetall
