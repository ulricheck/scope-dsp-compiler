/* SHARC Lab T3 round 4 probe (original): conditional Type 3 moves on a circular buffer (HV-condL, DOMAIN_V13 B3).
 * a = input0, b = input1 (COMP sets EQ/GE), off = input2 clamped to 0..3, m = input3 clamped to 1..3 in the code.
 * Buffer B+0..7 holds 100..107 (B+4..7 are guards), I1 = B + off, M1 = m, L1 = 4.
 * R5 = 77; IF EQ R5 = DM(I1, M1); then IF GE DM(I1, M1) = R9 with R9 = 55.
 * Outputs: R5, I - B after the load, I - B after the store, and the words at B+0..B+4 (read back with L1 = 0).
 * Saves I1, M1, L1, B1 on entry and restores them (B first) before the exit. Contract v0.13 forms only (B3).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _priv;
.GLOBAL t4_condl_sync;
t4_condl_sync:
        DM(_priv + 12) = I1;
        DM(_priv + 13) = M1;
        DM(_priv + 14) = L1;
        DM(_priv + 15) = B1;
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = DM(input2, I7);
        R4 = DM(input3, I7);
        R12 = 0;
        R13 = 3;
        R2 = MAX(R2, R12);
        R2 = MIN(R2, R13);                /* off: 0..3 */
        R12 = 1;
        R4 = MAX(R4, R12);
        R4 = MIN(R4, R13);                /* m: 1..3 (|M| < L = 4) */
        DM(_priv + 17) = R4;
        R6 = 100;
        DM(_priv + 0) = R6;
        R6 = 101;
        DM(_priv + 1) = R6;
        R6 = 102;
        DM(_priv + 2) = R6;
        R6 = 103;
        DM(_priv + 3) = R6;
        R6 = 104;
        DM(_priv + 4) = R6;
        R6 = 105;
        DM(_priv + 5) = R6;
        R6 = 106;
        DM(_priv + 6) = R6;
        R6 = 107;
        DM(_priv + 7) = R6;
        B1 = _priv + 0;                     /* also sets I1 */
        DM(_priv + 19) = B1;
        R3 = DM(_priv + 19);                /* B */
        R6 = R3 + R2;
        DM(_priv + 18) = R6;
        L1 = 4;
        M1 = DM(_priv + 17);
        I1 = DM(_priv + 18);
        R5 = 77;
        R9 = 55;
        COMP(R0, R1);
        IF EQ R5 = DM(I1, M1);
        DM(_priv + 19) = I1;
        R7 = DM(_priv + 19);
        R7 = R7 - R3;
        COMP(R0, R1);
        IF GE DM(I1, M1) = R9;
        DM(_priv + 19) = I1;
        R8 = DM(_priv + 19);
        R8 = R8 - R3;
        L1 = 0;
        B1 = _priv + 0;                     /* I1 = B */
        R10 = DM(0, I1);                    /* premodify, no update, L1 = 0: B + 0 .. B + 4 */
        R11 = DM(1, I1);
        R14 = DM(2, I1);
        R4 = DM(3, I1);
        R6 = DM(4, I1);                     /* guard word: must stay 104 */
        B1 = DM(_priv + 15);                /* B first: writing B also sets I */
        I1 = DM(_priv + 12);
        M1 = DM(_priv + 13);
        L1 = DM(_priv + 14);
        DM(_out0, I7) = R5;
        DM(_out1, I7) = R7;
        DM(_out2, I7) = R8;
        DM(_out3, I7) = R10;
        DM(_out4, I7) = R11;
        DM(_out5, I7) = R14;
        JUMP ret_sync (DB);
        DM(_out6, I7) = R4;
        DM(_out7, I7) = R6;
.ENDSEG;
