/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern in a T14/T15 PM data access address.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = PM(_priv);
        R1 = PM(_priv, I15);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
