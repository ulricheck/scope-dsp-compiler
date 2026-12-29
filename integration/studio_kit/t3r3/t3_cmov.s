/* SHARC Lab T3 round 3 probe (original): conditional Type 3 moves (HV-condmove). a = input0, b = input1 (COMP sets
 * EQ), off = input2 clamped to 0..5 in the code; buffer B+0..7 holds 100..107, I1 = B + off, M1 = 1, L1 = 0.
 * R5 = 77; IF EQ R5 = DM(I1, M1); then IF EQ DM(I1, M1) = R9 with R9 = 55. Outputs: R5, I - B after the load,
 * I - B after the store, and the buffer words at B + off, B + off + 1, B + off + 2. Uses --probe-ext (P4).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4, _out5, _priv;
.GLOBAL t3_cmov_sync;
t3_cmov_sync:
        DM(_priv + 8) = I1;
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = DM(input2, I7);
        R12 = 0;
        R13 = 5;
        R2 = MAX(R2, R12);
        R2 = MIN(R2, R13);                /* clamp to 0..5 */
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
        L1 = 0;
        M1 = 1;
        I1 = DM(_priv + 18);
        R5 = 77;
        R9 = 55;
        COMP(R0, R1);
        IF EQ R5 = DM(I1, M1);
        DM(_priv + 19) = I1;
        R7 = DM(_priv + 19);
        R7 = R7 - R3;
        COMP(R0, R1);
        IF EQ DM(I1, M1) = R9;
        DM(_priv + 19) = I1;
        R8 = DM(_priv + 19);
        R8 = R8 - R3;
        I1 = DM(_priv + 18);
        R10 = DM(0, I1);                    /* premodify, no update: B + off */
        R11 = DM(1, I1);                    /* B + off + 1 */
        R14 = DM(2, I1);                    /* B + off + 2 (<= B + 7) */
        B1 = DM(_priv + 11);                /* B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        DM(_out0, I7) = R5;
        DM(_out1, I7) = R7;
        DM(_out2, I7) = R8;
        DM(_out3, I7) = R10;
        JUMP ret_sync (DB);
        DM(_out4, I7) = R11;
        DM(_out5, I7) = R14;
.ENDSEG;
