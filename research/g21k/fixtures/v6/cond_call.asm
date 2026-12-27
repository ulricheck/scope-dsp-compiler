! SHARC Lab g21k lane: contract v0.6 kernel cond_call, listing copied verbatim from
! integration/kernels/V6-KERNELS.md (main 6f1a2a5). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL cond_call;
.EXTERN ret_sync;
cond_call:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF GT CALL (PC, cond_call_clip) (DB);
        NOP;
        NOP;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
cond_call_clip:
        JUMP (PC, cond_call_ret) (DB), F0 = PASS F1;
        NOP;
        NOP;
cond_call_ret:
        RTS;
.ENDSEG;
