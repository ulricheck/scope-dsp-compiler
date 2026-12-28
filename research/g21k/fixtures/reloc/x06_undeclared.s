/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: a name with no .EXTERN and no definition in T14 and T8.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(undecl_data);
        JUMP undecl_code;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
