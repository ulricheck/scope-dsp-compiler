/* SHARC Lab T3 round 7 cross-DSP source (original, D-052), loaded on DSP 3.
 * A sample counter in one private word: c = c + 1 every sample, out0 = c. out1 = input0 (a constant the kit sets).
 * Both outputs are wired to the reader on DSP 4, so each gets a slot in DSP 3's sync block (module/SYNC-SLOTS.md).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _priv;
.GLOBAL t7_cnt_sync;
t7_cnt_sync:
        R0 = DM(_priv);
        R1 = 0x00000001;
        R0 = R0 + R1;
        R2 = DM(input0, I7);
        DM(_priv) = R0;
        JUMP ret_sync (DB);
        DM(_out0, I7) = R0;
        DM(_out1, I7) = R2;
.ENDSEG;
