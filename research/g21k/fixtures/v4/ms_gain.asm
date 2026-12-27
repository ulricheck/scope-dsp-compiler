! SHARC Lab g21k lane: contract v0.4 kernel ms_gain, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL ms_gain;
.EXTERN ret_sync;
ms_gain:
        R8 = DM(0xC100, I7);
        R12 = DM(0xC102, I7);
        R0 = DM(0xC104, I7);
        R4 = DM(0xC300);
        F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;
        DM(0xC10A, I7) = R1;
        JUMP ret_sync (DB);
        DM(0xC106, I7) = R2;
        DM(0xC108, I7) = R3;
.ENDSEG;
