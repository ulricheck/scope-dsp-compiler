! SHARC Lab g21k lane: contract v0.6 kernel loop6, listing copied verbatim from
! integration/kernels/V6-KERNELS.md (main 6f1a2a5). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL loop6;
.EXTERN ret_sync;
loop6:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = 0xFFFFFFFF;
loop6_top:
        F0 = F0 * F1;
        R2 = R2 + R3;
        IF NE JUMP (PC, loop6_top), ELSE F0 = F0 + F1;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
