! SHARC Lab g21k lane: contract v0.4 kernel midside, listing copied verbatim from
! integration/kernels/V4-KERNELS.md (main 9335a85). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL midside;
.EXTERN ret_sync;
midside:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC102, I7);
        F2 = F0 + F1, F3 = F0 - F1;
        JUMP ret_sync (DB);
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R3;
.ENDSEG;
