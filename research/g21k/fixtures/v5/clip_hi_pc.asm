! SHARC Lab g21k lane: contract v0.5 kernel clip_hi_pc, listing copied verbatim from
! integration/kernels/V5-KERNELS.md (main d2e7644). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL clip_hi_pc;
.EXTERN ret_sync;
clip_hi_pc:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF LE JUMP (PC, clip_hi_pc_keep);
        F0 = PASS F1;
clip_hi_pc_keep:
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
.ENDSEG;
