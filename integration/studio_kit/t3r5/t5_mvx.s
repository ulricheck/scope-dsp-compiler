/* SHARC Lab T3 round 5 probe (original): a written overflowing product in the single-function form (D-045,
 * recorded only). F0, F4 = input0..1; F9 = F0 * F4. Outputs: ASTAT after the instruction; STKY; F9.
 * Runs after t5_mvw, so STKY.MVS is not attributable here. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2;
.GLOBAL t5_mvx_sync;
t5_mvx_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        F9 = F0 * F4;
        DM(_out0, I7) = ASTAT;
        JUMP ret_sync (DB);
        DM(_out1, I7) = STKY;
        DM(_out2, I7) = R9;
.ENDSEG;
