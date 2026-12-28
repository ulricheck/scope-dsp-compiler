! SHARC Lab g21k lane: contract v0.10 kernel fields, listing copied verbatim from
! integration/kernels/V10-KERNELS.md (main 5fe3799). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL fields;
.EXTERN ret_sync;
fields:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = FEXT R0 BY R1;
        R3 = FEXT R0 BY 8:8;
        R4 = FEXT R0 BY 24:8 (SE);
        R5 = FDEP R3 BY 0:8;
        R5 = R5 OR FDEP R4 BY 16:8;
        R6 = FDEP R4 BY R1 (SE);
        R8 = 0;
        R8 = R8 OR FDEP R2 BY 4:12 (SE);
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R5;
        DM(0xC108, I7) = R6;
        DM(0xC10A, I7) = R8;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
