/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Externs in data fields: Type 14 DM(sym +- k), Type 15 DM(sym +- k, I7), Type 17 ureg = sym +- k.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, _out0, _out1, _priv;
.GLOBAL sync;
sync:
        R0 = DM(_priv);                     /* T14 load, addend 0 */
        R1 = DM(_priv + 1);                 /* T14 load, +1 */
        R2 = DM(_priv + 7);                 /* T14 load, +7 */
        R3 = DM(_priv - 1);                 /* T14 load, -1 */
        F4 = DM(_priv + 0x10);              /* T14 load, hex addend, F register */
        DM(_priv) = R5;                     /* T14 store, 0 */
        DM(_priv + 2) = R6;                 /* T14 store, +2 */
        DM(_priv - 2) = R7;                 /* T14 store, -2 */
        R8 = DM(input0, I7);                /* T15 load, pad 0 */
        R9 = DM(input1, I7);                /* T15 load, pad 1 */
        F10 = DM(input2, I7);               /* T15 load, pad 2 */
        R11 = DM(input0 + 1, I7);           /* T15 load, +1 */
        R12 = DM(input1 - 1, I7);           /* T15 load, -1 */
        R13 = DM(_priv + 3, I7);            /* T15 load on _priv */
        DM(_out0, I7) = R0;                 /* T15 store, out 0 */
        DM(_out1, I7) = F1;                 /* T15 store, out 1 */
        DM(_out0 + 1, I7) = R2;             /* T15 store, +1 */
        DM(_out1 - 1, I7) = R3;             /* T15 store, -1 */
        I0 = _priv;                         /* T17 I, 0 */
        I1 = _priv + 4;                     /* T17 I, +4 */
        I2 = _priv - 4;                     /* T17 I, -4 */
        B3 = _priv + 8;                     /* T17 B */
        B4 = _priv;                         /* T17 B, 0 */
        M5 = _priv + 1;                     /* T17 M */
        M6 = _priv - 1;                     /* T17 M, -1 */
        L7 = _priv + 2;                     /* T17 L (symbol as a length) */
        R14 = _priv + 5;                    /* T17 R */
        R15 = input0;                       /* T17 R on a pad symbol */
        I3 = _out0 + 1;                     /* T17 I on an out symbol */
        JUMP ret_sync (DB);                 /* T8 exit */
        NOP;
        NOP;
.ENDSEG;
