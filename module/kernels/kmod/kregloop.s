/* SHARC Lab module lane test kernel kregloop (original, symbolic, MODULE-PACKAGING.md s.2).
 * input0 = x (f32), input1 = n (param i32 pad), _out0 = y. The loop runs n times for
 * 1 <= n <= 255 (guard: n <= 0 or n - 256 >= 0 skips it), so its trip bound is 255.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0;
.GLOBAL kregloop_sync;
kregloop_sync:
        R0 = DM(input0, I7);                /* T15 x */
        R1 = DM(input1, I7);                /* T15 n */
        R2 = 0x00000000;                    /* T17 */
        R3 = 0xFFFFFF00;                    /* T17 -256 */
        R4 = R1 + R2;                       /* T2 flags of n */
        IF LE JUMP (PC, kregloop_b1), ELSE R2 = R1 + R3; /* T9 n <= 0 */
        IF GE JUMP (PC, kregloop_b1);       /* T8 n >= 256 */
        LCNTR = R1, DO kregloop_e0 UNTIL LCE; /* T12 count from R1 */
kregloop_e0:
        F0 = F0 + F0;                       /* T2 1-word body */
kregloop_b1:
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_out0, I7) = R0;                 /* T15 delay slot */
        NOP;                                /* T21 */
.ENDSEG;
