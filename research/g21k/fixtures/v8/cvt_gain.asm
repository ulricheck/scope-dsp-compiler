! SHARC Lab g21k lane: contract v0.8 kernel cvt_gain, listing copied verbatim from
! integration/kernels/V8-KERNELS.md (main cc84bde). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL cvt_gain;
.EXTERN ret_sync;
cvt_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = 0xFFFFFFE1;
        F3 = FLOAT R0 BY R2;
        F3 = F3 * F1;
        R4 = 31;
        R5 = FIX F3 BY R4;
        DM(0xC104, I7) = R5;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
