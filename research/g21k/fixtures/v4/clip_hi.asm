! SHARC Lab g21k lane: contract v0.4 kernel clip_hi, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL clip_hi;
.EXTERN ret_sync;
clip_hi:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF LE JUMP clip_hi_keep;
        F0 = PASS F1;
clip_hi_keep:
        DM(0xC104, I7) = R0;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
