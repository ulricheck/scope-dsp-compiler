! SHARC Lab g21k lane: contract v0.6 kernel nest_db, listing copied verbatim from
! integration/kernels/V6-KERNELS.md (main 6f1a2a5). Wrapper lines 1-5 and the last line are ours.
.SEGMENT /PM seg_sync;
.GLOBAL nest_db;
.EXTERN ret_sync;
nest_db:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        CALL (PC, nest_db_outer) (DB);
        F0 = F0 * F1;
        F3 = PASS F2;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
nest_db_outer:
        CALL (PC, nest_db_inner), F0 = F0 + F3;
        RTS (DB), F0 = F0 * F1;
        NOP;
        NOP;
nest_db_inner:
        COMP(F0, F3);
        IF GT RTS, ELSE F0 = PASS F3;
        RTS;
.ENDSEG;
