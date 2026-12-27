! SHARC Lab g21k lane: contract v0.8 kernel clamp_i, listing copied verbatim from
! integration/kernels/V8-KERNELS.md (main cc84bde). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL clamp_i;
.EXTERN ret_sync;
clamp_i:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = DM(0xC304);
        R0 = MAX(R0, R1);
        R0 = MIN(R0, R2);
        R4 = R0 AND R3;
        R5 = R0 XOR R3;
        R5 = NOT R5;
        R4 = R4 OR R5;
        R6 = CLIP R0 BY R3;
        DM(0xC104, I7) = R4;
        DM(0xC106, I7) = R6;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
