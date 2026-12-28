/* SHARC Lab T3 round 2 probe (original): multiply and add with the same destination (HV-prec).
 * F8 = F0 * F4, F8 = F8 + F12 with F0, F4, F8, F12 = input0..3. Out: F8 (the sum wins under the contract).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0;
.GLOBAL t3_prec_sync;
t3_prec_sync:
        R0 = DM(input0, I7);
        R4 = DM(input1, I7);
        R8 = DM(input2, I7);
        R12 = DM(input3, I7);
        F8 = F0 * F4, F8 = F8 + F12;
        JUMP ret_sync (DB);
        DM(_out0, I7) = R8;
        NOP;
.ENDSEG;
