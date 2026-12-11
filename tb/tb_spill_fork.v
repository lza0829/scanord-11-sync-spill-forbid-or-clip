`timescale 1ns/1ps
`include "timing_params.vh"

// Sync-over-window spill fork verification.
//
// Three cores share clk/rst:
//   u_clip    widened sync, mode = clip intruded segment (spill_forbid=0)
//   u_forbid  identical geometry, mode = reject whole frame (spill_forbid=1)
//   u_legal   default sync width — the green control / neighbor isolation probe
//
// On the same spill sample the two policies must be mutually exclusive:
// clip still delivers (active > 0, shorter than the control), forbid delivers
// nothing (active == 0). The control frame must always stay green at 128.
module tb_spill_fork;
    reg clk;
    reg rst_n;
    reg [3:0] hsw;          // programmed h sync width for the two widened cores
    reg [3:0] vsw;

    wire hsync_c, vsync_c, de_c, fend_c, mid_c, kill_c, ov_c, risk_c;
    wire hsync_f, vsync_f, de_f, fend_f, mid_f, kill_f, ov_f, risk_f;
    wire hsync_l, vsync_l, de_l, fend_l, mid_l, kill_l, ov_l, risk_l;
    wire [`X_W-1:0] x_c, y_c, x_f, y_f, x_l, y_l;
    wire [7:0] fid_c, fid_f, fid_l;
    wire [3:0] hbo_c, hfo_c, vbo_c, vfo_c;
    wire [3:0] hbo_f, hfo_f, vbo_f, vfo_f;
    wire [3:0] hbo_l, hfo_l, vbo_l, vfo_l;

    integer fail;
    integer active_c, active_f, active_l;
    integer hl_c, hl_f, hl_l;
    integer nonzero_blank_c, nonzero_blank_f;

    scan_core u_clip (
        .clk(clk), .rst_n(rst_n),
        .pol_h_low(1'b1), .pol_v_low(1'b1),
        .mid_arm(1'b0), .mid_line(5'd0), .porch_load(1'b0),
        .h_back_i(4'd0), .h_front_i(4'd0), .v_back_i(4'd0), .v_front_i(4'd0),
        .h_sync_w_i(hsw), .v_sync_w_i(vsw), .spill_forbid(1'b0),
        .hsync(hsync_c), .vsync(vsync_c), .de(de_c),
        .pix_x(x_c), .pix_y(y_c),
        .frame_end(fend_c), .frame_id(fid_c), .mid_fire(mid_c),
        .h_back_o(hbo_c), .h_front_o(hfo_c), .v_back_o(vbo_c), .v_front_o(vfo_c),
        .sync_overlap(ov_c), .frame_kill(kill_c), .risk_latched(risk_c)
    );

    scan_core u_forbid (
        .clk(clk), .rst_n(rst_n),
        .pol_h_low(1'b1), .pol_v_low(1'b1),
        .mid_arm(1'b0), .mid_line(5'd0), .porch_load(1'b0),
        .h_back_i(4'd0), .h_front_i(4'd0), .v_back_i(4'd0), .v_front_i(4'd0),
        .h_sync_w_i(hsw), .v_sync_w_i(vsw), .spill_forbid(1'b1),
        .hsync(hsync_f), .vsync(vsync_f), .de(de_f),
        .pix_x(x_f), .pix_y(y_f),
        .frame_end(fend_f), .frame_id(fid_f), .mid_fire(mid_f),
        .h_back_o(hbo_f), .h_front_o(hfo_f), .v_back_o(vbo_f), .v_front_o(vfo_f),
        .sync_overlap(ov_f), .frame_kill(kill_f), .risk_latched(risk_f)
    );

    scan_core u_legal (
        .clk(clk), .rst_n(rst_n),
        .pol_h_low(1'b1), .pol_v_low(1'b1),
        .mid_arm(1'b0), .mid_line(5'd0), .porch_load(1'b0),
        .h_back_i(4'd0), .h_front_i(4'd0), .v_back_i(4'd0), .v_front_i(4'd0),
        .h_sync_w_i(4'd0), .v_sync_w_i(4'd0), .spill_forbid(1'b1),
        .hsync(hsync_l), .vsync(vsync_l), .de(de_l),
        .pix_x(x_l), .pix_y(y_l),
        .frame_end(fend_l), .frame_id(fid_l), .mid_fire(mid_l),
        .h_back_o(hbo_l), .h_front_o(hfo_l), .v_back_o(vbo_l), .v_front_o(vfo_l),
        .sync_overlap(ov_l), .frame_kill(kill_l), .risk_latched(risk_l)
    );

    initial begin
        clk = 0;
        forever #5 clk = ~clk;
    end

    integer frame;
    localparam integer FRAME_CYC = `H_TOTAL * `V_TOTAL;
    localparam integer NOMINAL   = `H_ACTIVE_W * `V_ACTIVE_W; // 128

    task reset_counters;
        begin
            active_c = 0; active_f = 0; active_l = 0;
            hl_c = 0; hl_f = 0; hl_l = 0;
            nonzero_blank_c = 0; nonzero_blank_f = 0;
        end
    endtask

    task run_one_frame;
        integer i;
        begin
            reset_counters;
            for (i = 0; i < FRAME_CYC; i = i + 1) begin
                @(posedge clk);
                if (de_c) active_c = active_c + 1;
                if (de_f) active_f = active_f + 1;
                if (de_l) active_l = active_l + 1;
                if (!hsync_c) hl_c = hl_c + 1;
                if (!hsync_f) hl_f = hl_f + 1;
                if (!hsync_l) hl_l = hl_l + 1;
                if (!de_c && ((x_c != 0) || (y_c != 0))) nonzero_blank_c = nonzero_blank_c + 1;
                if (!de_f && ((x_f != 0) || (y_f != 0))) nonzero_blank_f = nonzero_blank_f + 1;
            end
        end
    endtask

    task check_frame;
        input [8*16-1:0] tag;
        input integer expect_clip;
        input integer expect_forbid;
        input integer expect_hw;
        begin
            // Control sample: legal sync always green at the nominal count.
            if (active_l != NOMINAL) begin
                $display("SPILL_FAIL %0s control_active=%0d expect=%0d", tag, active_l, NOMINAL);
                fail = 1;
            end
            if (ov_l != 0 || kill_l != 0) begin
                $display("SPILL_FAIL %0s control_overlap ov=%b kill=%b", tag, ov_l, kill_l);
                fail = 1;
            end
            // Clip: product delivered, but never more than the control window.
            if (active_c != expect_clip) begin
                $display("SPILL_FAIL %0s clip_active=%0d expect=%0d", tag, active_c, expect_clip);
                fail = 1;
            end
            // Forbid: whole frame rejected, no product beat at all.
            if (active_f != expect_forbid) begin
                $display("SPILL_FAIL %0s forbid_active=%0d expect=%0d", tag, active_f, expect_forbid);
                fail = 1;
            end
            // Mutual exclusivity on the same spill sample: clip > 0 iff forbid == 0.
            if (expect_clip > 0 && !((active_c > 0) && (active_f == 0))) begin
                $display("SPILL_FAIL %0s mutex clip=%0d forbid=%0d", tag, active_c, active_f);
                fail = 1;
            end
            // Killed/blank beats must not carry coordinates.
            if (nonzero_blank_c != 0 || nonzero_blank_f != 0) begin
                $display("SPILL_FAIL %0s blank_nonzero c=%0d f=%0d", tag, nonzero_blank_c, nonzero_blank_f);
                fail = 1;
            end
            // Sync pulse width on the wire must equal the programmed width,
            // on every line, on both widened cores; neighbor keeps its own.
            if (hl_c != expect_hw * `V_TOTAL || hl_f != expect_hw * `V_TOTAL) begin
                $display("SPILL_FAIL %0s hsync_widths c=%0d f=%0d expect=%0d",
                         tag, hl_c, hl_f, expect_hw * `V_TOTAL);
                fail = 1;
            end
            if (hl_l != `H_SYNC_W * `V_TOTAL) begin
                $display("SPILL_FAIL %0s neighbor_hsync=%0d", tag, hl_l);
                fail = 1;
            end
        end
    endtask

    initial begin
        fail = 0;
        hsw = 4'd0;
        vsw = 4'd0;
        rst_n = 0;
        repeat (6) @(posedge clk);
        rst_n = 1;

        // Phase 0 — cold start with a widened sync already in forbid mode:
        // the delivery lamp must follow the forbid policy from the first frame.
        // Width 10 occupies 3 leading columns (distinct from later phases).
        hsw = 4'd10;
        vsw = 4'd0;
        run_one_frame;
        if (kill_f != 1'b1 || active_f != 0) begin
            $display("SPILL_FAIL coldstart kill=%b forbid_active=%0d", kill_f, active_f);
            fail = 1;
        end
        if (active_c != NOMINAL - 3 * `V_ACTIVE_W) begin
            $display("SPILL_FAIL coldstart clip_active=%0d expect=%0d",
                     active_c, NOMINAL - 3 * `V_ACTIVE_W);
            fail = 1;
        end
        if (active_l != NOMINAL) begin
            $display("SPILL_FAIL coldstart control=%0d", active_l);
            fail = 1;
        end
        if (hl_c != 10 * `V_TOTAL || hl_f != 10 * `V_TOTAL) begin
            $display("SPILL_FAIL coldstart hsync c=%0d f=%0d", hl_c, hl_f);
            fail = 1;
        end

        // Phase 1 — no spill: legal width, both policies stay green.
        hsw = 4'd4;
        run_one_frame;
        check_frame("no_spill", NOMINAL, NOMINAL, `H_SYNC_W);

        // Phase 2 — shallow spill: 1 leading column occupied (width 8 > H0=7).
        hsw = 4'd8;
        run_one_frame;
        check_frame("shallow", NOMINAL - `V_ACTIVE_W, 0, 8);
        if (kill_c != 1'b0 || kill_f != 1'b1) begin
            $display("SPILL_FAIL shallow lamps clip_kill=%b forbid_kill=%b", kill_c, kill_f);
            fail = 1;
        end

        // Phase 3 — deep spill: 5 leading columns occupied (width 12).
        hsw = 4'd12;
        run_one_frame;
        check_frame("deep", NOMINAL - 5 * `V_ACTIVE_W, 0, 12);
        if (active_c >= NOMINAL - `V_ACTIVE_W) begin
            $display("SPILL_FAIL deep_not_shorter clip=%0d", active_c);
            fail = 1;
        end

        // Phase 4 — back to legal width after a spill: lamps clear, green again.
        hsw = 4'd4;
        run_one_frame;
        check_frame("recovered", NOMINAL, NOMINAL, `H_SYNC_W);
        if (kill_c != 1'b0 || kill_f != 1'b0) begin
            $display("SPILL_FAIL recovered lamps clip=%b forbid=%b", kill_c, kill_f);
            fail = 1;
        end

        // Neighbor ledger: the legal core's own sync occupancy must never be
        // rewritten into either widened core's pattern (distinct low counts).
        if (hl_l == hl_c || hl_l == hl_f) begin
            $display("SPILL_FAIL neighbor_sync_copied legal=%0d clip=%0d forbid=%0d",
                     hl_l, hl_c, hl_f);
            fail = 1;
        end

        if (fail) begin
            $display("SPILL_FAIL");
            $finish;
        end
        $display("SPILL_PASS nominal=%0d shallow_clip=%0d deep_clip=%0d forbid=0 control=%0d",
                 NOMINAL, NOMINAL - `V_ACTIVE_W, NOMINAL - 5 * `V_ACTIVE_W, NOMINAL);
        $finish;
    end
endmodule
