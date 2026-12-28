/* SHARC Lab module lane test kernel karrays (original, symbolic, MODULE-PACKAGING.md s.2).
 * Layout: input0 = x; private: c = _priv + 0..3 (param_array), h = _priv + 4..7 (circ, L = 4),
 * h pointer = _priv + 8, st = _priv + 9..11 (state_array); _out0 = y (f32), _out1 = z (i32).
 * Covers Type 17 B = _priv + k, Type 14 DM(_priv + k) both ways, Type 3/4 streams, a counted
 * loop, a non-delayed CALL/RTS and an absolute internal conditional jump. Not run on hardware.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _priv;
.GLOBAL karrays_sync;
karrays_sync:
        B0 = _priv + 4;                     /* T17 circ base h (also sets I0) */
        L0 = 4;                             /* T17 circ length */
        I0 = DM(_priv + 8);                 /* T14 saved pointer of h */
        M0 = 1;                             /* T17 */
        R0 = DM(input0, I7);                /* T15 x */
        DM(I0, M0) = R0;                    /* T3 circ write + advance */
        B1 = _priv;                         /* T17 c stream */
        L1 = 0;                             /* T17 */
        R2 = 0x00000000;                    /* T17 */
        LCNTR = 4, DO karrays_e0 UNTIL LCE; /* T12 4 passes */
        R1 = DM(I0, M0);                    /* T3 circ read */
        R3 = DM(I1, 1);                     /* T4 c[k] */
        F1 = F1 * F3;                       /* T2 */
karrays_e0:
        F2 = F2 + F1;                       /* T2 */
        CALL (PC, karrays_sq);              /* T8 relative call, non-delayed */
        DM(_priv + 9) = R2;                 /* T14 st[0] */
        DM(_priv + 11) = R0;                /* T14 st[2] */
        DM(_out0, I7) = R2;                 /* T15 y */
        R4 = PASS R0;                       /* T2 */
        COMP(F2, F0);                       /* T2 */
        IF GE JUMP karrays_b1;              /* T8 absolute internal (type 2 against sync) */
        R4 = PASS R2;                       /* T2 */
karrays_b1:
        DM(_out1, I7) = R4;                 /* T15 z */
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_priv + 8) = I0;                 /* T14 delay slot: save the pointer of h */
        L0 = 0;                             /* T17 delay slot: restore L0 */
karrays_sq:
        F2 = F2 * F2;                       /* T2 */
        RTS;                                /* T11 non-delayed */
.ENDSEG;
