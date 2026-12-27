! SHARC Lab g21k lane: contract v0.7 kernel mf_loop, listing copied verbatim from
! integration/kernels/V7-KERNELS.md (main d59c444). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL mf_loop;
.EXTERN ret_sync;
mf_loop:
        R0 = DM(0xC100, I7);
        R8 = DM(0xC102, I7);
        R4 = DM(0xC300);
        R12 = DM(0xC302);
        LCNTR = 4, DO (PC, 3) UNTIL LCE;
        F1 = F0 * F4, F8 = F8 + F12;
        F0 = PASS F1;
        F12 = F12 - F4;
        DM(0xC104, I7) = R0;
        DM(0xC106, I7) = R8;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
