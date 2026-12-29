/* SHARC Lab T3 round 3 probe (original): condition loop DO UNTIL EQ whose e-2 sets AZ (HV-dot). k = input0 (1..3).
 * R1 = k, R3 = 1. Body: e-2: R1 = R1 - R3 (AZ when R1 reaches 0); e-1: MODIFY(I1, M1) counts passes (I1 from 0, M1 = 1,
 * L1 = 0, no memory access); e: NOP. The loop ends after k passes if the test sees the new AZ, after k + 1 if it sees the
 * previous pass's. Both terminate. Outputs: passes, final R1. Uses --probe-ext (P3, P5).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _priv;
.GLOBAL t3_dot_sync;
t3_dot_sync:
        DM(_priv + 8) = I1;
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        R0 = DM(input0, I7);
        R3 = 1;
        R1 = PASS R0;                       /* AZ = 0 for k >= 1 */
        L1 = 0;
        B1 = 0;
        M1 = 1;
        DO t3d_e UNTIL EQ;
        R1 = R1 - R3;
        MODIFY (I1, M1);
t3d_e:
        NOP;
        DM(_priv + 14) = I1;
        B1 = DM(_priv + 11);                /* B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        R2 = DM(_priv + 14);
        JUMP ret_sync (DB);
        DM(_out0, I7) = R2;
        DM(_out1, I7) = R1;
.ENDSEG;
