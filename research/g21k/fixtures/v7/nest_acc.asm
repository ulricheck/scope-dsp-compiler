! SHARC Lab g21k lane: contract v0.7 kernel nest_acc, listing copied verbatim from
! integration/kernels/V7-KERNELS.md (main d59c444). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL nest_acc;
.EXTERN ret_sync;
nest_acc:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = DM(0xC304);
        F4 = PASS F0;
        LCNTR = 2, DO nest_acc_outer UNTIL LCE;
        LCNTR = R3, DO nest_acc_inner UNTIL LCE;
nest_acc_inner:
        F0 = F0 * F1;
        F0 = F0 + F2;
        F5 = PASS F0;
nest_acc_outer:
        F4 = F4 + F5;
        DM(0xC104, I7) = R4;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
