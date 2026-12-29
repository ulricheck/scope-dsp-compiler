/* SHARC Lab T3 round 3 probe (original): read-only record of the OS DAG7 registers and of STKY at sync entry
 * (prerequisite for HV-cb7, which is deferred: a MODIFY through I7 is only safe once B7 and L7 are known).
 * input0 is unused. Outputs: I7 with bit 0 cleared (bit 0 is wclk & 1 and differs between the halves), M7, L7, B7 as stored
 * by Type 14, and STKY. Uses --probe-ext (P1, STKY only).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _out2, _out3, _out4, _priv;
.GLOBAL t3_dag7_sync;
t3_dag7_sync:
        DM(_priv + 0) = I7;
        DM(_priv + 1) = M7;
        DM(_priv + 2) = L7;
        DM(_priv + 3) = B7;
        DM(_out4, I7) = STKY;
        R1 = DM(_priv + 0);
        R2 = 1;
        R3 = R1 AND R2;
        R1 = R1 - R3;                       /* I7 with bit 0 (wclk parity) cleared: both halves agree */
        DM(_out0, I7) = R1;
        R1 = DM(_priv + 1);
        DM(_out1, I7) = R1;
        R1 = DM(_priv + 2);
        DM(_out2, I7) = R1;
        R1 = DM(_priv + 3);
        JUMP ret_sync (DB);
        DM(_out3, I7) = R1;
        NOP;
.ENDSEG;
