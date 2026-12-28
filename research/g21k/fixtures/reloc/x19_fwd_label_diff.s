/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: difference of two forward internal labels in a T17 data field.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
        R0 = lab_d - lab_c;
        NOP;
lab_c:  NOP;
lab_d:  NOP;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
