/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: PC-relative T8 JUMP/CALL to an extern.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        JUMP (PC, ret_sync);
        CALL (PC, ret_sync) (DB);
        NOP;
        NOP;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
