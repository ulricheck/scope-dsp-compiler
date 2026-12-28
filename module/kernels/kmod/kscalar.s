/* SHARC Lab module lane test kernel kscalar (original, symbolic, MODULE-PACKAGING.md s.2).
 * Layout: input0 = x (sync_in f32), input1 = g (param f32, HYP-P1 pad), _out0 = y,
 * _priv + 0 = s (state f32). Not run on hardware.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _priv;
.GLOBAL kscalar_sync;
kscalar_sync:
        R0 = DM(input0, I7);                /* T15 x */
        R1 = DM(input1, I7);                /* T15 g (pad) */
        R2 = DM(_priv);                     /* T14 s */
        LCNTR = 4, DO kscalar_e0 UNTIL LCE; /* T12 4 passes, 2-word body */
        F3 = F0 - F2;                       /* T2 */
kscalar_e0:
        F2 = F2 + F3;                       /* T2 */
        F4 = F2 * F1;                       /* T2 */
        COMP(F4, F0);                       /* T2 */
        IF LT JUMP (PC, kscalar_b1);        /* T8 relative, non-delayed */
        F4 = PASS F0;                       /* T2 */
kscalar_b1:
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_priv) = R2;                     /* T14 delay slot: store s */
        DM(_out0, I7) = R4;                 /* T15 delay slot: store y */
.ENDSEG;
