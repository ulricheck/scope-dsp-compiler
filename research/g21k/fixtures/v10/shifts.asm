! SHARC Lab g21k lane: contract v0.10 kernel shifts, listing copied verbatim from
! integration/kernels/V10-KERNELS.md (main 5fe3799). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL shifts;
.EXTERN ret_sync;
shifts:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = LSHIFT R0 BY R1;
        R3 = ASHIFT R0 BY R1;
        R4 = ROT R0 BY R1;
        R5 = LSHIFT R0 BY -16;
        R5 = R5 OR LSHIFT R0 BY 16;
        R6 = ASHIFT R3 BY -4;
        R7 = R2 XOR R4;
        R6 = R6 OR ASHIFT R7 BY 1;
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R3;
        DM(0xC108, I7) = R4;
        DM(0xC10A, I7) = R5;
        DM(0xC10C, I7) = R6;
        DM(0xC10E, I7) = R7;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
