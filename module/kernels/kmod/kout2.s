/* SHARC Lab module lane test kernel kout2 (original, module/OUTPUT-PAIRS.md): a counter c (state i32)
 * advanced by the param d each sample, and two sync outputs y0 = c, y1 = 2c. Not run on hardware. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _priv;
.GLOBAL kout2_sync;
kout2_sync:
        R1 = DM(input0, I7);                /* T15 d (param pad) */
        R0 = DM(_priv);                     /* T14 c */
        R0 = R0 + R1;                       /* T2 c + d */
        R1 = R0 + R0;                       /* T2 2c */
        DM(_priv) = R0;                     /* T14 store c */
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_out0, I7) = R0;                 /* T15 delay slot: y0 */
        DM(_out1, I7) = R1;                 /* T15 delay slot: y1 */
.ENDSEG;
