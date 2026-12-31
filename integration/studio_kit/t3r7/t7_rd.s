/* SHARC Lab T3 round 7 cross-DSP reader (original, D-052), loaded on DSP 4.
 * Copies its two inputs to its two outputs: out0 = input0, out1 = input1. The kit wires DSP 3's t7_cnt outputs to
 * the inputs, so they read DSP 3's sync-block slots, and wires these outputs and t7_cnt's counter to node "trace".
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1;
.GLOBAL t7_rd_sync;
t7_rd_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        JUMP ret_sync (DB);
        DM(_out0, I7) = R0;
        DM(_out1, I7) = R1;
.ENDSEG;
