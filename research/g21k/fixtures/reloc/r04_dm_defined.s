/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Defined DM symbols (.VAR in a DM segment) in Type 14/15/17 fields, and DM .VAR
 * initialisers holding symbols. Not a kernel; never run. */
.SEGMENT /DM seg_dmda;
.GLOBAL gvar;
.VAR pad0;
.VAR buf[4];
.VAR gvar;
.VAR ptr = buf;
.VAR ptr2 = buf + 2;
.ENDSEG;
.SEGMENT /PM seg_sync;
.EXTERN ret_sync;
.GLOBAL sync;
sync:
        R0 = DM(buf);                       /* T14 defined DM, 0 */
        R1 = DM(buf + 3);                   /* T14 defined DM, +3 */
        DM(gvar) = R1;                      /* T14 store, global DM */
        R2 = DM(buf + 1, I7);               /* T15 defined DM */
        I0 = buf;                           /* T17 I = DM symbol */
        B1 = buf + 2;                       /* T17 B = DM symbol + 2 */
        R3 = pad0;                          /* T17 R = DM symbol at offset 0 */
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
