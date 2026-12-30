/* SHARC Lab T3 round 6 probe (original): R2 = R0 * R1 (SSFR), contract forms only (D-049). R0, R1 = input0..1.
 * Output: R2. Rows inside DOMAIN_V2 are judged against lab::v11; rows in (a), (b) or (c) are recorded only.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0;
.GLOBAL t6_ssfrv_sync;
t6_ssfrv_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        JUMP ret_sync (DB);
        R2 = R0 * R1 (SSFR);
        DM(_out0, I7) = R2;
.ENDSEG;
