/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern in the 6-bit T4 post-modify field DM(I7, sym).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(I7, _priv);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
