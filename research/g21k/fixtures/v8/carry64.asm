! SHARC Lab g21k lane: contract v0.8 kernel carry64, listing copied verbatim from
! integration/kernels/V8-KERNELS.md (main cc84bde). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL carry64;
.EXTERN ret_sync;
carry64:
        R0 = DM(0xC200);
        R1 = DM(0xC202);
        R2 = DM(0xC100, I7);
        R3 = DM(0xC300);
        R0 = R0 + R2;
        R1 = R1 + R3 + CI;
        DM(0xC200) = R0;
        DM(0xC202) = R1;
        R4 = R0 - R2;
        R5 = R1 - R3 + CI - 1;
        DM(0xC104, I7) = R5;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
