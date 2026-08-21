module formal_counter(input logic clk, input logic rst_n);
  logic [2:0] count;
  always_ff @(posedge clk) begin
    if (!rst_n) count <= '0;
    else count <= count + 3'd1;
    assert(count <= 3'd7);
  end
endmodule
