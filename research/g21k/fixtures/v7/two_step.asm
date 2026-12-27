! SHARC Lab g21k lane: contract v0.7 kernel two_step, listing copied verbatim from
! integration/kernels/V7-KERNELS.md (main d59c444). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL two_step;
.EXTERN ret_sync;
two_step:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        LCNTR = 3, DO two_step_end UNTIL LCE;
        F0 = F0 * F1;
two_step_end:
        F0 = F0 + F2;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
