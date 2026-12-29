/* SHARC Lab T3 round 3 probe (original): CB7S on a DAG operation through I7 with L7 = 0 (HV-cb7, partial).
 * MODIFY(I7, M1) with M1 = 0 leaves I7 unchanged and accesses no memory. input0 is unused.
 * Outputs: STKY before, STKY after, I7 before - I7 after (0 expected). Uses --probe-ext (P1, P3).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _out2, _priv;
.GLOBAL t3_cb7_sync;
t3_cb7_sync:
        DM(_priv + 8) = I1;
        DM(_priv + 9) = M1;
        DM(_priv + 10) = L1;
        DM(_priv + 11) = B1;
        M1 = 0;
        DM(_out0, I7) = STKY;
        DM(_priv + 12) = I7;
        MODIFY (I7, M1);
        DM(_out1, I7) = STKY;
        DM(_priv + 13) = I7;
        R1 = DM(_priv + 12);
        R2 = DM(_priv + 13);
        R1 = R1 - R2;
        B1 = DM(_priv + 11);                /* B first: writing B also sets I */
        I1 = DM(_priv + 8);
        M1 = DM(_priv + 9);
        L1 = DM(_priv + 10);
        JUMP ret_sync (DB);
        DM(_out2, I7) = R1;
        NOP;
.ENDSEG;
