`include "timing_params.vh"

// Sync former: active-low pulses from beam counts (polarity hook for topics).
// The effective sync width is programmable at runtime; a widened pulse is what
// can spill into the active window. A zero override keeps the compact default.
module sync_form (
    input  wire [`X_W:0]        h_count,
    input  wire [`Y_W:0]        v_count,
    input  wire [3:0]           h_sync_w_i,
    input  wire [3:0]           v_sync_w_i,
    input  wire                 pol_h_low,
    input  wire                 pol_v_low,
    output wire                 hsync,
    output wire                 vsync
);
    localparam [3:0] H_DEF = `H_SYNC_W;
    localparam [3:0] V_DEF = `V_SYNC_W;

    wire [3:0] h_eff = (h_sync_w_i == 4'd0) ? H_DEF : h_sync_w_i;
    wire [3:0] v_eff = (v_sync_w_i == 4'd0) ? V_DEF : v_sync_w_i;

    wire h_raw_n = ~(h_count < {2'b00, h_eff});
    wire v_raw_n = ~(v_count < {2'b00, v_eff});
    assign hsync = pol_h_low ? h_raw_n : ~h_raw_n;
    assign vsync = pol_v_low ? v_raw_n : ~v_raw_n;
endmodule
