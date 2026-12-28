/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * A module-shaped body in the MODULE-PACKAGING.md s.2 spelling (pads input<i>, outputs
 * _out<j>, private region _priv + off, exit JUMP ret_sync (DB)). Original code, not a
 * sharc-kc output; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _priv;
.GLOBAL sync;
sync:
        R0 = DM(input0, I7);                /* sync_in pad 0 */
        R1 = DM(input1, I7);                /* param pad 1 */
        R2 = DM(_priv);                     /* state off 0 */
        I0 = _priv + 1;                     /* circ buffer start, off 1 */
        B0 = _priv + 1;
        L0 = 4;
        R3 = DM(_priv + 5);                 /* circ pointer word, off 5 */
        LCNTR = 2, DO acc_end UNTIL LCE;
        R2 = R2 + R0;
acc_end: R2 = R2 + R1;
        DM(_priv) = R2;
        DM(_priv + 5) = R3;
        JUMP ret_sync (DB);
        DM(_out0, I7) = R2;
        NOP;
.ENDSEG;
