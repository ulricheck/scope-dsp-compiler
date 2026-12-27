! SHARC Lab g21k lane: contract v0.6 kernel call_gain, listing copied verbatim from
! integration/kernels/V6-KERNELS.md (main 6f1a2a5). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL call_gain;
.EXTERN ret_sync;
call_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        CALL call_gain_mul;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
call_gain_mul:
        F0 = F0 * F1;
        RTS;
.ENDSEG;
