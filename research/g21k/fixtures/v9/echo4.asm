! SHARC Lab g21k lane: contract v0.9 kernel echo4, listing copied verbatim from
! integration/kernels/V9-KERNELS.md (main e6f28f0). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL echo4;
.EXTERN ret_sync;
echo4:
        B3 = 0xC240;
        L3 = 4;
        I3 = DM(0xC212);
        M3 = 0xFFFFFFFF;
        B4 = 0xC240;
        L4 = 4;
        M4 = 3;
        R0 = DM(0xC100, I7);
        DM(I3, M3) = R0;
        DM(0xC212) = I3;
        I4 = DM(0xC212);
        R1 = DM(I4, M4);
        R2 = DM(I4, M4);
        R3 = DM(0xC304);
        I5 = 0xC300;
        R4 = DM(2, I5);
        F1 = F1 * F3;
        F2 = F2 * F4;
        F5 = F1 + F2;
        DM(0xC104, I7) = R5;
        DM(0xC213) = I4;
        DM(0xC214) = L4;
        DM(0xC215) = M3;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
