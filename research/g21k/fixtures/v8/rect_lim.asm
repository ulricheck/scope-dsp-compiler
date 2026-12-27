! SHARC Lab g21k lane: contract v0.8 kernel rect_lim, listing copied verbatim from
! integration/kernels/V8-KERNELS.md (main cc84bde). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL rect_lim;
.EXTERN ret_sync;
rect_lim:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R5 = DM(0xC302);
        F2 = ABS F0;
        F2 = MIN(F2, F1);
        F3 = -F2;
        F3 = MAX(F3, F0);
        COMP(F0, F1);
        IF GT F3 = PASS F2;
        R4 = TRUNC F3 BY R5;
        F6 = FLOAT R4;
        DM(0xC104, I7) = R3;
        DM(0xC106, I7) = R4;
        DM(0xC108, I7) = R6;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
