/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: extern with two constants and a parenthesised negative constant.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(_priv + 1 + 2);
        R1 = DM(_priv + (-1));
        R2 = DM(_priv - 1 - 1);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
