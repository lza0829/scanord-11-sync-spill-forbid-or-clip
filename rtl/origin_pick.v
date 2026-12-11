`include "timing_params.vh"

// Coordinate origin authority.
//
//   mode_window = 1  window-anchored zero base: coordinates are valid only
//                    while in_active is high; every blank/killed beat reads 0.
//   mode_window = 0  sync-tail origin fork (coordinate zero at the sync end).
//
// Pure dataflow mux — no storage, no latch.
module origin_pick (
    input  wire [`X_W-1:0] pix_x_raw,
    input  wire [`Y_W-1:0] pix_y_raw,
    input  wire            in_active,
    input  wire            mode_window,
    output wire [`X_W-1:0] pix_x,
    output wire [`Y_W-1:0] pix_y
);
    wire gate = in_active | ~mode_window;
    assign pix_x = gate ? pix_x_raw : {`X_W{1'b0}};
    assign pix_y = gate ? pix_y_raw : {`Y_W{1'b0}};
endmodule
