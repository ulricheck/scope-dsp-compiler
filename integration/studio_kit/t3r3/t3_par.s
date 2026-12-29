/* SHARC Lab T3 round 3 probe (original): conditional PC-relative jump with a parallel compute (HV-par).
 * a = input0, b = input1; COMP(a, b) sets EQ. R2 = 10, R3 = 1; IF EQ JUMP (PC, 2), R2 = R2 + R3; R2 = R2 + 100 (skipped
 * when taken). Output R2: EQ false gives 110 (compute suppressed) or 111 (executed); EQ true gives 11.
 * Uses --probe-ext (P2).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0;
.GLOBAL t3_par_sync;
t3_par_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = 10;
        R3 = 1;
        R4 = 100;
        COMP(R0, R1);
        IF EQ JUMP (PC, t3p_t), R2 = R2 + R3;
        R2 = R2 + R4;
t3p_t:
        JUMP ret_sync (DB);
        DM(_out0, I7) = R2;
        NOP;
.ENDSEG;
