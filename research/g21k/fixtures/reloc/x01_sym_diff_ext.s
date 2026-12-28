/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: difference of two externs in a T14 address.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(_priv - input0);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
