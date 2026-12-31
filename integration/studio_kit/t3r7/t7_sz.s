/* SHARC Lab T3 round 7 probe (original, D-052): BTST, then IF SZ / IF NOT SZ (contract v0.16, DOMAIN_V16 s.2/s.3).
 * R0 = x = input0, R1 = p = input1, R2 = a = input2, R3 = b = input3. Assembled with lab-asm --contract 16.
 *   out0 = BTST x BY p;  IF SZ     -> a, else b      (register count)
 *   out1 = same test;    IF NOT SZ -> b, else a      (same answer through the other condition)
 *   out2 = BTST x BY 31; IF SZ     -> a, else b
 *   out3 = BTST x BY 0;  IF NOT SZ -> b, else a
 * Each conditional PASS directly follows its BTST (rule F1: sz is known only after BTST). PASS writes no SZ.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2, _out3;
.GLOBAL t7_sz_sync;
t7_sz_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        R2 = DM(input2, I7);
        R3 = DM(input3, I7);
        R4 = PASS R3;
        R5 = PASS R2;
        R6 = PASS R3;
        R7 = PASS R2;
        BTST R0 BY R1;
        IF SZ R4 = PASS R2;
        IF NOT SZ R5 = PASS R3;
        BTST R0 BY 31;
        IF SZ R6 = PASS R2;
        BTST R0 BY 0;
        IF NOT SZ R7 = PASS R3;
        DM(_out0, I7) = R4;
        DM(_out1, I7) = R5;
        JUMP ret_sync (DB);
        DM(_out2, I7) = R6;
        DM(_out3, I7) = R7;
.ENDSEG;
