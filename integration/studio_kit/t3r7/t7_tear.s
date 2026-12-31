/* SHARC Lab T3 round 7 probe (original, D-052): counts the samples in which its input word changed.
 * Private words: prev (the input of the last sample), changes. Each sample: if input0 != prev, changes += 1.
 * out0 = changes, out1 = the input as this sample read it. Recorded only: the kit sets input0 to 32 new values with
 * a settle after each. A set that reaches the module whole is one change; one whose two halves arrive in two
 * messages is seen as new, old, new (three changes), as the VCV developer reports for driver 57f785d.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _priv;
.GLOBAL t7_tear_sync;
t7_tear_sync:
        R0 = DM(input0, I7);
        R1 = DM(_priv);
        R2 = DM(_priv + 1);
        R3 = 0x00000001;
        R4 = 0x00000000;
        COMP(R0, R1);
        IF NE R4 = PASS R3;
        R2 = R2 + R4;
        DM(_priv) = R0;
        DM(_priv + 1) = R2;
        JUMP ret_sync (DB);
        DM(_out0, I7) = R2;
        DM(_out1, I7) = R0;
.ENDSEG;
