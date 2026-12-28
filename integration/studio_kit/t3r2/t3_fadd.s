/* SHARC Lab T3 round 2 probe (original): float add ties at the card's precision (RND32 = 0, HV-tie).
 * x = input0, y = input1 (float). F2 = x + y; F3 = F2 - x shows the rounded-away residue that the
 * truncating DM store of F2 hides. Outputs: F2 (stored), F3, x * y, (x * y) - x.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3;
.GLOBAL t3_fadd_sync;
t3_fadd_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        F2 = F0 + F1;
        F3 = F2 - F0;
        F4 = F0 * F1;
        F5 = F4 - F0;
        DM(_out0, I7) = R2;
        DM(_out1, I7) = R3;
        JUMP ret_sync (DB);
        DM(_out2, I7) = R4;
        DM(_out3, I7) = R5;
.ENDSEG;
