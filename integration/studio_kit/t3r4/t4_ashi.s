/* SHARC Lab T3 round 4 probe (original): immediate-count shifter flags (HV-ashi, DOMAIN_V13 F2i).
 * x = input0, z = input1. ASTAT is stored after a priming PASS and after each shifter op with an immediate count.
 * Outputs: ASTAT after PASS, ASHIFT BY 1, BY 4, BY 31, BY -1, OR ASHIFT BY 1, LSHIFT BY 1; then the results of
 * ASHIFT BY 1, ASHIFT BY 31, OR ASHIFT BY 1, LSHIFT BY 1. Uses --probe-ext (P1).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8, _out9, _out10;
.GLOBAL t4_ashi_sync;
t4_ashi_sync:
        R0 = DM(input0, I7);
        R2 = DM(input1, I7);
        R14 = 1;
        R14 = PASS R14;                     /* ALU flags known: az an av ac as ai af = 0 */
        DM(_out0, I7) = ASTAT;
        R4 = ASHIFT R0 BY 1;
        DM(_out1, I7) = ASTAT;
        R5 = ASHIFT R0 BY 4;
        DM(_out2, I7) = ASTAT;
        R6 = ASHIFT R0 BY 31;
        DM(_out3, I7) = ASTAT;
        R7 = ASHIFT R0 BY -1;
        DM(_out4, I7) = ASTAT;
        R2 = R2 OR ASHIFT R0 BY 1;
        DM(_out5, I7) = ASTAT;
        R8 = LSHIFT R0 BY 1;
        DM(_out6, I7) = ASTAT;
        DM(_out7, I7) = R4;
        DM(_out8, I7) = R6;
        JUMP ret_sync (DB);
        DM(_out9, I7) = R2;
        DM(_out10, I7) = R8;
.ENDSEG;
