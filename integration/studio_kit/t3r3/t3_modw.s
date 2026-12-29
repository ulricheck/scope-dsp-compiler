/* SHARC Lab T3 round 3 probe (original): MODIFY on a circular buffer (HV-modwrap). off = input0, m = input1,
 * len = input2; B1 = private buffer, I1 = B + off, M1 = m, L1 = len. Outputs: I - B after MODIFY(I1, M1), and after a
 * second MODIFY(I1, M1). No memory is accessed through I1. Uses --probe-ext (P3).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _priv;
.GLOBAL t3_modw_sync;
t3_modw_sync:
        DM(_priv + 8) = I1;
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = DM(input2, I7);
        DM(_priv + 16) = R1;
        DM(_priv + 17) = R2;
        B1 = _priv + 0;                     /* also sets I1 */
        DM(_priv + 19) = B1;
        R3 = DM(_priv + 19);                /* B */
        R6 = R3 + R0;
        DM(_priv + 18) = R6;
        M1 = DM(_priv + 16);
        L1 = DM(_priv + 17);
        I1 = DM(_priv + 18);
        MODIFY (I1, M1);
        DM(_priv + 19) = I1;
        R7 = DM(_priv + 19);
        R7 = R7 - R3;
        MODIFY (I1, M1);
        DM(_priv + 19) = I1;
        R8 = DM(_priv + 19);
        R8 = R8 - R3;
        B1 = DM(_priv + 11);                /* B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        JUMP ret_sync (DB);
        DM(_out0, I7) = R7;
        DM(_out1, I7) = R8;
.ENDSEG;
