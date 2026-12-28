/* SHARC Lab module lane test kernel kroute (original, symbolic, MODULE-PACKAGING.md s.2 + G4-A4 s.9).
 * Layout: input0 = x, input1 = d, input2 = s, input3 = g (pads); private: buf = _priv + 0..7 (circ, L = 8),
 * buf pointer = _priv + 8, n = _priv + 9 (state); scratch words after the s.2 layout, .abi slot order:
 *   scratch d 10
 *   scratch s 11
 * Module: pads 4, outputs 1, private words 12
 * Params d and s are routed into M0 / M1 (Type 15 pad read into a dead data register, Type 14 store to
 * the scratch word, Type 14 load into the DAG register) and used as circ modifies. Not run on hardware.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, input2, input3, _out0, _priv;
.GLOBAL kroute_sync;
kroute_sync:
        B0 = _priv;                         /* T17 circ base buf (also sets I0) */
        L0 = 8;                             /* T17 circ length */
        I0 = DM(_priv + 8);                 /* T14 saved pointer of buf */
        R2 = DM(input1, I7);                /* T15 param d (pad 1) into the dead R2 */
        DM(_priv + 10) = R2;                /* T14 scratch d */
        M0 = DM(_priv + 10);                /* T14 scratch d into M0 (DAG register write) */
        R1 = DM(input0, I7);                /* T15 x (DAG access right after a DAG write: +1) */
        DM(I0, M0) = R1;                    /* T3 circ write, advance by d */
        R2 = DM(input2, I7);                /* T15 param s (pad 2) into the dead R2 */
        DM(_priv + 11) = R2;                /* T14 scratch s */
        M1 = DM(_priv + 11);                /* T14 scratch s into M1 */
        R0 = DM(I0, M1);                    /* T3 circ read, advance by s (+1) */
        R3 = DM(input3, I7);                /* T15 param g (data, not routed) */
        F0 = F0 * F3;                       /* T2 */
        R4 = DM(_priv + 9);                 /* T14 state n */
        R5 = 1;                             /* T17 */
        R4 = R4 + R5;                       /* T2 */
        DM(_priv + 9) = R4;                 /* T14 state n */
        DM(_out0, I7) = R0;                 /* T15 y */
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_priv + 8) = I0;                 /* T14 delay slot: save the pointer of buf */
        L0 = 0;                             /* T17 delay slot: restore L0 */
.ENDSEG;
