/* SHARC Lab T3 round 6 probe (original): BTST and the shifter flags SZ, SV, SS (DOMAIN_V10 s.3/s.4, D-049).
 * R0 = x = input0, R1 = p = input1. Each BTST is followed by a store of ASTAT: the register-count form
 * BTST R0 BY R1, then the immediate form at n = 0, 1, 15, 30, 31, 32, 63, 127.
 * Uses --probe-ext (P1): recorded only. The conditions IF SZ / IF NOT SZ are not used: lab-asm refuses them
 * (outside the contract until the SV/SZ checks are settled), and no encoding is invented here.
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, input1, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _out8;
.GLOBAL t6_btst_sync;
t6_btst_sync:
        R0 = DM(input0, I7);
        R1 = DM(input1, I7);
        BTST R0 BY R1;
        DM(_out0, I7) = ASTAT;
        BTST R0 BY 0;
        DM(_out1, I7) = ASTAT;
        BTST R0 BY 1;
        DM(_out2, I7) = ASTAT;
        BTST R0 BY 15;
        DM(_out3, I7) = ASTAT;
        BTST R0 BY 30;
        DM(_out4, I7) = ASTAT;
        BTST R0 BY 31;
        DM(_out5, I7) = ASTAT;
        BTST R0 BY 32;
        DM(_out6, I7) = ASTAT;
        BTST R0 BY 63;
        DM(_out7, I7) = ASTAT;
        JUMP ret_sync (DB);
        BTST R0 BY 127;
        DM(_out8, I7) = ASTAT;
.ENDSEG;
