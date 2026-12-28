/* SHARC Lab T3 round 2 probe (original): Type 4 immediate postmodify with L != 0 (HV-imm6wrap).
 * off = input0, m = input1 (unused), len = input2; same buffer and save/restore as t3_dagc.
 * Outputs: I-B and the value read after R = DM(I1, 1), after R = DM(I1, -1), and after R = DM(I1, 3).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _out2, _out3, _out4, _out5, _priv;
.GLOBAL t3_dagi_sync;
t3_dagi_sync:
        DM(_priv + 8) = I1;                 /* save the OS's DAG1 register set 1 */
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        R0 = DM(input0, I7);                /* off */
        R1 = DM(input1, I7);                /* m */
        R2 = DM(input2, I7);                /* len */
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
        DM(_priv + 16) = R1;
        DM(_priv + 17) = R2;
        B1 = _priv + 0;                     /* also sets I1 */
        DM(_priv + 19) = B1;
        R3 = DM(_priv + 19);                /* B */
        R6 = R3 + R0;
        DM(_priv + 18) = R6;                /* B + off */
        M1 = DM(_priv + 16);
        L1 = DM(_priv + 17);
        I1 = DM(_priv + 18);
        R7 = DM(I1, 1);
        DM(_priv + 19) = I1;
        R8 = DM(_priv + 19);
        R8 = R8 - R3;
        I1 = DM(_priv + 18);
        R9 = DM(I1, -1);
        DM(_priv + 19) = I1;
        R10 = DM(_priv + 19);
        R10 = R10 - R3;
        I1 = DM(_priv + 18);
        R11 = DM(I1, 3);
        DM(_priv + 19) = I1;
        R12 = DM(_priv + 19);
        R12 = R12 - R3;
        B1 = DM(_priv + 11);                /* restore B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        DM(_out0, I7) = R8;
        DM(_out1, I7) = R7;
        DM(_out2, I7) = R10;
        DM(_out3, I7) = R9;
        JUMP ret_sync (DB);
        DM(_out4, I7) = R12;
        DM(_out5, I7) = R11;
.ENDSEG;
