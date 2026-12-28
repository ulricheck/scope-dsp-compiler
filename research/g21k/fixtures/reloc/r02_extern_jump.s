/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Externs in Type 8 absolute JUMP/CALL address fields. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, ext_fn;
.GLOBAL sync;
sync:
        CALL ext_fn;                        /* T8 CALL, addend 0 */
        CALL ext_fn (DB);                   /* T8 CALL (DB) */
        NOP;
        NOP;
        CALL ext_fn + 3;                    /* T8 CALL, +3 */
        CALL ext_fn - 1;                    /* T8 CALL, -1 */
        IF EQ JUMP ext_fn;                  /* T8 conditional JUMP */
        IF NE CALL ext_fn (DB);             /* T8 conditional CALL (DB) */
        NOP;
        NOP;
        JUMP ext_fn + 0x10;                 /* T8 JUMP, hex addend */
        JUMP ret_sync - 2 (DB);             /* T8 JUMP (DB), -2 */
        NOP;
        NOP;
        JUMP ret_sync (DB);                 /* T8 exit */
        NOP;
        NOP;
.ENDSEG;
