/* SHARC Lab module lane test kernel kread (original, module/OUTPUT-PAIRS.md): y = x, one sync input and
 * one sync output, to read a neighbour's output on the same DSP. Not run on hardware. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0;
.GLOBAL kread_sync;
kread_sync:
        R0 = DM(input0, I7);                /* T15 x */
        JUMP ret_sync (DB);                 /* T8 exit */
        DM(_out0, I7) = R0;                 /* T15 delay slot: y */
        NOP;                                /* delay slot */
.ENDSEG;
