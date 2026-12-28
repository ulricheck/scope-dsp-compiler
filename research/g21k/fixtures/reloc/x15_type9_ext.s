/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: short PC-relative T9 JUMP (PC, ext) with a compute, to an extern.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, ret_sync), R0 = R0 + R1;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
