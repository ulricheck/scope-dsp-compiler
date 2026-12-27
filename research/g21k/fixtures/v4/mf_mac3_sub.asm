! SHARC Lab g21k lane: contract v0.4 kernel mf_mac3_sub, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL mf_mac3_sub;
.EXTERN ret_sync;
mf_mac3_sub:
        R1 = DM(0xC100, I7);
        R5 = DM(0xC102, I7);
        R0 = DM(0xC104, I7);
        R4 = DM(0xC106, I7);
        R12 = DM(0xC108, I7);
        F8 = F1 * F5;
        F2 = F0 * F4, F9 = F8 - F12;
        F3 = F9 + F2;
        JUMP ret_sync (DB);
        DM(0xC10A, I7) = R3;
        NOP;
.ENDSEG;
