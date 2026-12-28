/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Spelling probe: difference of two internal labels in a T17 data field.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _priv;
.GLOBAL sync;
sync:
lab_a:  NOP;
lab_b:  NOP;
        R0 = lab_b - lab_a;
        R1 = DM(lab_b - lab_a + _priv);
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
