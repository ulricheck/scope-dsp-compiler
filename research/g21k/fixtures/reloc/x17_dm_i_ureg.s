/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern as a T15 address with a non-I7 index and as a T15 I-register load.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(input0, I0);
        I1 = DM(_priv, I7);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
