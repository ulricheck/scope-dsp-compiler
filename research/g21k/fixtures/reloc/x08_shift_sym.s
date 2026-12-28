/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern in the T6 data8 shift field.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = LSHIFT R1 BY _priv;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
