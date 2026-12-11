`include "timing_params.vh"

// Active pixel window + zero-based coordinates inside the window.
// The raw window keeps its fixed porch geometry; h/v_sync_overlap mark the
// beats where a widened (programmed) sync pulse has pushed into that window.
module active_window (
    input  wire [`X_W:0]        h_count,
    input  wire [`Y_W:0]        v_count,
    input  wire [3:0]           h_sync_w_i,
    input  wire [3:0]           v_sync_w_i,
    output wire                 de,
    output wire                 h_sync_overlap,
    output wire                 v_sync_overlap,
    output wire [`X_W-1:0]      pix_x,
    output wire [`Y_W-1:0]      pix_y
);
    localparam [3:0] H_DEF = `H_SYNC_W;
    localparam [3:0] V_DEF = `V_SYNC_W;
    localparam integer H0 = `H_SYNC_W + `H_BACK_W;
    localparam integer V0 = `V_SYNC_W + `V_BACK_W;

    wire [3:0] h_eff = (h_sync_w_i == 4'd0) ? H_DEF : h_sync_w_i;
    wire [3:0] v_eff = (v_sync_w_i == 4'd0) ? V_DEF : v_sync_w_i;

    wire h_active;
    wire v_active;
    assign h_active = (h_count >= H0) && (h_count < (H0 + `H_ACTIVE_W));
    assign v_active = (v_count >= V0) && (v_count < (V0 + `V_ACTIVE_W));
    assign de = h_active & v_active;

    // A sync pulse longer than sync+back porch eats the leading window beats.
    assign h_sync_overlap = h_active & (h_count < {2'b00, h_eff});
    assign v_sync_overlap = v_active & (v_count < {2'b00, v_eff});

    assign pix_x = de ? (h_count - H0) : {`X_W{1'b0}};
    assign pix_y = de ? (v_count - V0) : {`Y_W{1'b0}};
endmodule
