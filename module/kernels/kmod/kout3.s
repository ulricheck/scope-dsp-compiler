/* SHARC Lab module lane test kernel kout3 (original, module/OUTPUT-PAIRS.md): a counter c (state i32)
 * advanced by the param d each sample, and three sync outputs y0 = c, y1 = 2c, y2 = 3c, so a reader
 * can tell which output and which sample it saw. Not run on hardware. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _out2, _priv;
.GLOBAL kout3_sync;
kout3_sync:
        R1 = DM(input0, I7);                /* T15 d (param pad) */
        R0 = DM(_priv);                     /* T14 c */
        R0 = R0 + R1;                       /* T2 c + d */
        R1 = R0 + R0;                       /* T2 2c */
        R2 = R1 + R0;                       /* T2 3c */
        DM(_priv) = R0;                     /* T14 store c */
        DM(_out0, I7) = R0;                 /* T15 y0 */
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_out1, I7) = R1;                 /* T15 delay slot: y1 */
        DM(_out2, I7) = R2;                 /* T15 delay slot: y2 */
.ENDSEG;
