! SHARC Lab g21k lane: contract v0.4 kernel repeat_gain, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL repeat_gain;
.EXTERN ret_sync;
repeat_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = 0xFFFFFFFF;
repeat_gain_loop:
        R2 = R2 + R3;
        IF NE JUMP repeat_gain_loop (DB);
        F0 = F0 * F1;
        NOP;
        JUMP ret_sync (DB);
        DM(0xC104, I7) = R0;
        NOP;
.ENDSEG;
