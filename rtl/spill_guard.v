`include "timing_params.vh"

// Sync-over-window spill policy fork.
//
//   mode_forbid = 1  整份拒收: any overlap seen in the frame latches a frame
//                    kill, so no product beat is delivered anywhere in that
//                    frame (de_out stays 0; frame_kill stays 1 until frame end).
//
//   mode_forbid = 0  侵占段踢出有效: product is still delivered, but every beat
//                    the widened sync occupies is removed from the active set
//                    (de_out low only on the intruded segment).
//
// The kill state is a clocked flip-flop cleared on reset and at frame_end —
// deliberately no level-sensitive latch, so the synthesis clean-room stays empty.
module spill_guard (
    input  wire            clk,
    input  wire            rst_n,
    input  wire            frame_end,
    input  wire            de_in,
    input  wire            sync_overlap,
    input  wire            mode_forbid,
    output wire            de_out,
    output reg             frame_kill
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            frame_kill <= 1'b0;
        else if (frame_end)
            frame_kill <= 1'b0;
        else if (mode_forbid && sync_overlap)
            frame_kill <= 1'b1;
    end

    // Clip mode: cut only the occupied beat. Forbid mode: cut the whole frame.
    assign de_out = de_in & ~sync_overlap & ~(mode_forbid & frame_kill);
endmodule
