/* SHARC Lab module lane test kernel kasync (original, symbolic, MODULE-PACKAGING.md s.2, ASYNC-PADS.md phase 1).
 * Layout: input0 = x (sync_in i32), input1 = a (async_in i32), input2 = m (async_in midi),
 * input3 = g (async_in f32), _out0 = y = x + a, _out1 = m, _out2 = g. Async pads are one plain word,
 * read with Type 14 Rn = DM(input<i>) (no I7). Not run on hardware.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _out1, _out2;
.GLOBAL kasync_sync;
kasync_sync:
        R0 = DM(input0, I7);                /* T15 x */
        R1 = DM(input1);                    /* T14 a (async_in) */
        R2 = R0 + R1;                       /* T2 */
        R3 = DM(input2);                    /* T14 m (async_in midi) */
        R4 = DM(input3);                    /* T14 g (async_in f32) */
        DM(_out0, I7) = R2;                 /* T15 y */
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_out1, I7) = R3;                 /* T15 delay slot: m */
        DM(_out2, I7) = R4;                 /* T15 delay slot: g */
.ENDSEG;
