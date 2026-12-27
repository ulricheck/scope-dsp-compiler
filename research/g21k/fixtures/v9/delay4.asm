! SHARC Lab g21k lane: contract v0.9 kernel delay4, listing copied verbatim from
! integration/kernels/V9-KERNELS.md (main e6f28f0). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL delay4;
.EXTERN ret_sync;
delay4:
        B0 = 0xC220;
        L0 = 4;
        I0 = DM(0xC210);
        M0 = 1;
        M1 = 0;
        R0 = DM(0xC100, I7);
        R1 = DM(M1, I0);
        DM(I0, M0) = R0;
        DM(0xC210) = I0;
        DM(0xC104, I7) = R1;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
