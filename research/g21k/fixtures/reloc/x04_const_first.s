/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: constant + extern (constant first) in T14 and T15.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(1 + _priv);
        R1 = DM(-1 + input0, I7);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
