/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern in a conditional T4/T3-style access with a compute (IF TRUE).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        IF TRUE R0 = DM(_priv, I7);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
