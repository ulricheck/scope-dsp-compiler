! SHARC Lab g21k lane: contract v0.10 kernel bits, listing copied verbatim from
! integration/kernels/V10-KERNELS.md (main 5fe3799). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL bits;
.EXTERN ret_sync;
bits:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R7 = DM(0xC302);
        R2 = BSET R0 BY R1;
        R3 = BCLR R2 BY 3;
        R4 = BTGL R3 BY R1;
        BTST R4 BY 31;
        R5 = PASS R0;
        IF LT JUMP (PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7;
        JUMP (PC, bits_done);
bits_neg:
        R6 = LSHIFT R0 BY -1;
bits_done:
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R3;
        DM(0xC108, I7) = R4;
        DM(0xC10A, I7) = R6;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
