! SHARC Lab g21k lane: contract v0.9 kernel fir4, listing copied verbatim from
! integration/kernels/V9-KERNELS.md (main e6f28f0). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL fir4;
.EXTERN ret_sync;
fir4:
        B2 = 0xC230;
        L2 = 4;
        I2 = DM(0xC211);
        I1 = 0xC300;
        L1 = 0;
        M0 = 1;
        R8 = 0;
        R0 = DM(0xC100, I7);
        DM(I2, M0) = R0;
        LCNTR = 4, DO fir4_end UNTIL LCE;
        R1 = DM(I2, M0);
        R2 = DM(I1, 1);
        F3 = F1 * F2;
fir4_end:
        F8 = F8 + F3;
        DM(0xC211) = I2;
        DM(0xC104, I7) = R8;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
