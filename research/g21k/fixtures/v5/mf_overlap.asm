! SHARC Lab g21k lane: contract v0.5 kernel mf_overlap, listing copied verbatim from
! integration/kernels/V5-KERNELS.md (main d2e7644). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL mf_overlap;
.EXTERN ret_sync;
mf_overlap:
        R0 = DM(0xC100, I7);
        R4 = DM(0xC102, I7);
        R8 = DM(0xC104, I7);
        R12 = DM(0xC106, I7);
        F8 = F0 * F4, F8 = F8 + F12;
        F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12;
        JUMP (PC, ret_sync) (DB);
        DM(0xC108, I7) = R8;
        DM(0xC10A, I7) = R9;
.ENDSEG;
