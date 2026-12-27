! SHARC Lab g21k lane: contract v0.4 kernel clip_lo_gain, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL clip_lo_gain;
.EXTERN ret_sync;
clip_lo_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF GE JUMP clip_lo_gain_done (DB);
        R2 = DM(0xC302);
        NOP;
        F0 = PASS F1;
clip_lo_gain_done:
        F3 = F0 * F2;
        JUMP ret_sync (DB);
        DM(0xC104, I7) = R3;
        NOP;
.ENDSEG;
