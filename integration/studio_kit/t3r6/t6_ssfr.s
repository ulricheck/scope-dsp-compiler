/* SHARC Lab T3 round 6 probe (original): Rn = Rx * Ry (SSFR) at the edges of contract v0.2 (DOMAIN_V2 step 3:
 * (a) x = y = -2^31, (b) the tie F = 2^31, (c) T in {0, -1} with F != 0), D-049. R0, R1 = input0..1.
 * Outputs: STKY at entry; ASTAT after the multiply; STKY at the end; R2 = R0 * R1 (SSFR).
 * Uses --probe-ext (P1): recorded only. t6_ssfrv runs the same rows without probe forms (judged where in domain).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3;
.GLOBAL t6_ssfr_sync;
t6_ssfr_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        DM(_out0, I7) = STKY;
        R2 = R0 * R1 (SSFR);
        DM(_out1, I7) = ASTAT;
        JUMP ret_sync (DB);
        DM(_out2, I7) = STKY;
        DM(_out3, I7) = R2;
.ENDSEG;
