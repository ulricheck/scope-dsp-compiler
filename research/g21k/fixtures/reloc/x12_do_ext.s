/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: T12 DO with an extern end.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        LCNTR = 2, DO ret_sync UNTIL LCE;
        NOP;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
