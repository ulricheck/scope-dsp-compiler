! SHARC Lab g21k lane: contract v0.5 kernel repeat_gain_pc, listing copied verbatim from
! integration/kernels/V5-KERNELS.md (main d2e7644). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL repeat_gain_pc;
.EXTERN ret_sync;
repeat_gain_pc:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = 0xFFFFFFFF;
repeat_gain_pc_loop:
        R2 = R2 + R3;
        IF NE JUMP (PC, repeat_gain_pc_loop) (DB);
        F0 = F0 * F1;
        NOP;
        JUMP (PC, ret_sync) (DB);
        DM(0xC104, I7) = R0;
        NOP;
.ENDSEG;
