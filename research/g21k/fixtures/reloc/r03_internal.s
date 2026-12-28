/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Internal code references: absolute Type 8 JUMP/CALL to labels (+- k), PC-relative
 * Type 8 JUMP/CALL (PC, lbl), Type 12 DO lbl UNTIL LCE ends, a Type 17 ureg = PM label,
 * and a reference into a second PM section. Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync;
.GLOBAL sync;
sync:
        JUMP fwd;                           /* T8 absolute, forward label */
back:   NOP;
        JUMP back;                          /* T8 absolute, backward label */
        JUMP back (DB);                     /* T8 absolute (DB) */
        NOP;
        NOP;
        CALL sub1;                          /* T8 absolute CALL, forward */
        IF EQ JUMP fwd + 1;                 /* T8 absolute, label + 1 */
        JUMP fwd - 1;                       /* T8 absolute, label - 1 */
        JUMP sync;                          /* T8 absolute, the section start symbol */
        JUMP (PC, fwd);                     /* T8 PC-relative, forward */
        JUMP (PC, back);                    /* T8 PC-relative, backward */
        CALL (PC, sub1) (DB);               /* T8 PC-relative CALL (DB) */
        NOP;
        NOP;
        LCNTR = 4, DO lend UNTIL LCE;       /* T12 immediate count, label end */
        R0 = R0 + R1;
lend:   R1 = R1 + R2;
        LCNTR = R3, DO lend2 UNTIL LCE;     /* T12 ureg count, label end */
lend2:  NOP;
        I8 = fwd;                           /* T17 I = PM label */
        R4 = back + 2;                      /* T17 R = PM label + 2 */
        JUMP other;                         /* T8 absolute into another PM section */
        CALL other + 1 (DB);                /* T8 absolute into another section, +1 */
        NOP;
        NOP;
fwd:    NOP;
        JUMP ret_sync (DB);
        NOP;
        NOP;
sub1:   RTS;
.ENDSEG;
.SEGMENT /PM seg_pmco;
        NOP;
other:  NOP;
        JUMP back;                          /* T8 absolute back into seg_sync */
        RTS;
.ENDSEG;
