`include "timing_params.vh"

// Top: scanline timing core (not a queue, not a renderer).
module scan_core (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 pol_h_low,
    input  wire                 pol_v_low,
    input  wire                 mid_arm,
    input  wire [`Y_W:0]        mid_line,
    input  wire                 porch_load,
    input  wire [3:0]           h_back_i,
    input  wire [3:0]           h_front_i,
    input  wire [3:0]           v_back_i,
    input  wire [3:0]           v_front_i,
    // Runtime sync-width overrides (0 = compact default). Widening past the
    // porch is exactly the "sync pushes into the active window" scenario.
    input  wire [3:0]           h_sync_w_i,
    input  wire [3:0]           v_sync_w_i,
    // Spill policy fork: 1 = reject whole frame, 0 = clip intruded segment.
    input  wire                 spill_forbid,
    output wire                 hsync,
    output wire                 vsync,
    output wire                 de,
    output wire [`X_W-1:0]      pix_x,
    output wire [`Y_W-1:0]      pix_y,
    output wire                 frame_end,
    output wire [7:0]           frame_id,
    output wire                 mid_fire,
    output wire [3:0]           h_back_o,
    output wire [3:0]           h_front_o,
    output wire [3:0]           v_back_o,
    output wire [3:0]           v_front_o,
    output wire                 sync_overlap,
    output wire                 frame_kill,
    output wire                 risk_latched
);
    wire [`X_W:0] h_count;
    wire [`Y_W:0] v_count;
    wire          h_wrap;
    wire          v_wrap;
    wire          core_rst_n;

    // Mid-fire can request a soft wipe of beam counters via rst_n AND.
    assign core_rst_n = rst_n & ~mid_fire;

    h_beam u_h (
        .clk     (clk),
        .rst_n   (core_rst_n),
        .h_count (h_count),
        .h_wrap  (h_wrap),
        .hsync_n ()
    );

    v_beam u_v (
        .clk     (clk),
        .rst_n   (core_rst_n),
        .h_wrap  (h_wrap),
        .v_count (v_count),
        .v_wrap  (v_wrap),
        .vsync_n ()
    );

    sync_form u_sf (
        .h_count     (h_count),
        .v_count     (v_count),
        .h_sync_w_i  (h_sync_w_i),
        .v_sync_w_i  (v_sync_w_i),
        .pol_h_low   (pol_h_low),
        .pol_v_low   (pol_v_low),
        .hsync       (hsync),
        .vsync       (vsync)
    );

    wire            de_raw;
    wire            h_overlap;
    wire            v_overlap;
    wire            de_front;
    wire            de_spill;
    wire [`X_W-1:0] pix_x_raw;
    wire [`Y_W-1:0] pix_y_raw;

    active_window u_aw (
        .h_count        (h_count),
        .v_count        (v_count),
        .h_sync_w_i     (h_sync_w_i),
        .v_sync_w_i     (v_sync_w_i),
        .de             (de_raw),
        .h_sync_overlap (h_overlap),
        .v_sync_overlap (v_overlap),
        .pix_x          (pix_x_raw),
        .pix_y          (pix_y_raw)
    );

    // Sync occupancy is the union of the horizontal and vertical intrusions.
    assign sync_overlap = de_raw & (h_overlap | v_overlap);

    // Front-porch classification hook: no front intrusion on this topic,
    // so the raw DE passes through unchanged.
    front_class u_fc (
        .de_raw  (de_raw),
        .in_front(1'b0),
        .mode_cut(1'b1),
        .de_adj  (de_front)
    );

    spill_guard u_sg (
        .clk          (clk),
        .rst_n        (rst_n),
        .frame_end    (v_wrap),
        .de_in        (de_front),
        .sync_overlap (sync_overlap),
        .mode_forbid  (spill_forbid),
        .de_out       (de_spill),
        .frame_kill   (frame_kill)
    );

    origin_pick u_op (
        .pix_x_raw   (pix_x_raw),
        .pix_y_raw   (pix_y_raw),
        .in_active   (de_spill),
        .mode_window (1'b1),
        .pix_x       (pix_x),
        .pix_y       (pix_y)
    );

    // frame_kill is already honored inside spill_guard.de_out; keep the AND so
    // the delivered enable can never forget a latched whole-frame rejection.
    assign de = de_spill & ~frame_kill;

    mid_event u_mid (
        .clk        (clk),
        .rst_n      (rst_n),
        .arm        (mid_arm),
        .fire_line  (mid_line),
        .v_count    (v_count),
        .h_wrap     (h_wrap),
        .fire_pulse (mid_fire)
    );

    // Latch audit watches the spill event line; the DFF itself is not a latch.
    latch_audit u_la (
        .clk          (clk),
        .rst_n        (rst_n),
        .suspect      (sync_overlap),
        .risk_latched (risk_latched)
    );

    frame_stamp u_fs (
        .clk       (clk),
        .rst_n     (rst_n),
        .frame_end (frame_end),
        .frame_id  (frame_id)
    );

    porch_book u_pb (
        .clk       (clk),
        .rst_n     (rst_n),
        .load_en   (porch_load),
        .h_back_i  (h_back_i),
        .h_front_i (h_front_i),
        .v_back_i  (v_back_i),
        .v_front_i (v_front_i),
        .h_back_o  (h_back_o),
        .h_front_o (h_front_o),
        .v_back_o  (v_back_o),
        .v_front_o (v_front_o)
    );

    assign frame_end = v_wrap;
endmodule
