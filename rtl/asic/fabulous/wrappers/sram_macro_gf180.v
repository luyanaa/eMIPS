`default_nettype none
(* blackbox *)
module gf180mcu_fd_ip_sram__sram256x8m8wm1 (
    input  CLK, CEN, GWEN,
    input  [7:0] WEN, A, D,
    output [7:0] Q
);
endmodule

// Single-port fallback adapter for GF180MCU: 4 x 256x8 1RW macros give
// 256x32 (1 KB). Port 0 writes have priority; port 1 reads are served when
// no write occurs in the same cycle (no 1RW1R macro exists in GF180MCU PDK).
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
    wire wr = ~csb0 & ~web0;
    wire cen = wr ? 1'b0 : csb1;
    wire gwen = wr ? 1'b0 : 1'b1;
    wire [7:0] a = wr ? addr0 : addr1;
    wire [31:0] bm = {{8{wmask0[3]}}, {8{wmask0[2]}}, {8{wmask0[1]}}, {8{wmask0[0]}}};
    wire [31:0] q;
    genvar i;
    generate
        for (i = 0; i < 4; i = i + 1) begin : g_byte
            gf180mcu_fd_ip_sram__sram256x8m8wm1 u_macro (
                .CLK(clk0), .CEN(cen), .GWEN(gwen),
                .WEN(wr ? ~bm[8*i +: 8] : 8'hFF),
                .A(a), .D(din0[8*i +: 8]), .Q(q[8*i +: 8])
            );
        end
    endgenerate
    assign dout1 = q;
    assign dout0 = 32'b0;
    wire unused_clk1 = clk1;
endmodule
`resetall
