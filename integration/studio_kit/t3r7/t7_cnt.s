/* SHARC Lab T3 round 7 cross-DSP source (original, D-052), loaded on DSP 3.
 * A sample counter in one private word: c = c + 1 every sample, out0 = c. out1 = input0 (a constant the kit sets).
 * out2 = input1: the kit wires t7_rd's out0 on DSP 4 back to input1, so out2 is the counter after a round trip
 * DSP 3 -> DSP 4 -> DSP 3, and out0 - out2 is the round trip in samples, both read on DSP 3 (one timebase).
 * out0 and out1 are wired to the reader on DSP 4, so each gets a slot in DSP 3's sync block (module/SYNC-SLOTS.md).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _priv;
.GLOBAL t7_cnt_sync;
t7_cnt_sync:
        R0 = DM(_priv);
        R1 = 0x00000001;
        R0 = R0 + R1;
        R2 = DM(input0, I7);
        R3 = DM(input1, I7);
        DM(_priv) = R0;
        DM(_out2, I7) = R3;
        JUMP ret_sync (DB);
        DM(_out0, I7) = R0;
        DM(_out1, I7) = R2;
.ENDSEG;
