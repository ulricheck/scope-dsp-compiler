/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern as a T12 immediate loop count.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        LCNTR = _priv, DO lend UNTIL LCE;
lend:   NOP;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
