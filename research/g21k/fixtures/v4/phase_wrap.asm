! SHARC Lab g21k lane: contract v0.4 kernel phase_wrap, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL phase_wrap;
.EXTERN ret_sync;
phase_wrap:
        R0 = DM(0xC200);
        R1 = DM(0xC300);
        F2 = F0 + F1;
        R3 = 0x3F800000;
        COMP(F2, F3);
        IF LT JUMP phase_wrap_store;
        F2 = F2 - F3;
phase_wrap_store:
        JUMP ret_sync (DB);
        DM(0xC200) = R2;
        DM(0xC104, I7) = R2;
.ENDSEG;
