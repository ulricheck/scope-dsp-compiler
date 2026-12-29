/* SHARC Lab T3 round 3 probe (original): condition loop DO UNTIL EQ (HV-dot), 4-instruction body, AZ written at e-3.
 * k = input0, clamped to 1..3. R1 = 1 << (k - 1); the shifter halves R1 each pass (shifts do not touch AZ) and
 * R2 = PASS R1 sets AZ once R1 is 0, after which AZ stays set: the loop ends under every reading of the test
 * timing (at most k + 3 passes). MODIFY(I1, M1) counts passes (I1 = B + pass, no memory access).
 * Outputs: passes, final R1. Uses --probe-ext (P3, P5).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _priv;
.GLOBAL t3_dot4_sync;
t3_dot4_sync:
        DM(_priv + 8) = I1;
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        R0 = DM(input0, I7);
        R12 = 1;
        R13 = 3;
        R0 = MAX(R0, R12);
        R0 = MIN(R0, R13);                /* clamp to 1..3 */
        R4 = 1;
        R5 = -1;
        R0 = R0 - R4;
        R1 = LSHIFT R4 BY R0;
        R9 = -1;
        R2 = PASS R1;                       /* AZ = 0 before the loop */
        L1 = 0;
        B1 = _priv + 0;                     /* also sets I1 */
        DM(_priv + 19) = B1;
        R3 = DM(_priv + 19);                /* B */
        M1 = 1;
        DO t3_dot4_e UNTIL EQ;
        R2 = PASS R1;                       /* AZ */
        MODIFY (I1, M1);
        R1 = LSHIFT R1 BY R9;
t3_dot4_e:
        NOP;
        DM(_priv + 19) = I1;
        R2 = DM(_priv + 19);
        R2 = R2 - R3;
        B1 = DM(_priv + 11);                /* B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        JUMP ret_sync (DB);
        DM(_out0, I7) = R2;
        DM(_out1, I7) = R1;
.ENDSEG;
