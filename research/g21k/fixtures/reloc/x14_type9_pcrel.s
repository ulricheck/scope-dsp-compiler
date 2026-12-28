/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: short PC-relative T9 JUMP (PC, lbl) with a compute, to an internal label.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        IF EQ JUMP (PC, t9l), R0 = R0 + R1;
        NOP;
t9l:    NOP;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
