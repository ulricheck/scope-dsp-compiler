! SHARC Lab g21k lane: contract v0.7 kernel pow_loop, listing copied verbatim from
! integration/kernels/V7-KERNELS.md (main d59c444). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL pow_loop;
.EXTERN ret_sync;
pow_loop:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        LCNTR = R2, DO pow_loop_end UNTIL LCE;
pow_loop_end:
        F0 = F0 * F1;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
