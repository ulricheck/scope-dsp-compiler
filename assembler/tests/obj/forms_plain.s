! assembler lane: lab.obj.v1 with no relocated field except the exit. Original synthetic source.
! Literal DM addresses and constants are not relocated.
.SEGMENT /PM seg_sync;
.GLOBAL plain_sync;
.EXTERN ret_sync;
plain_sync:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC212);
        R2 = 0x1234;
        I1 = 0xC000;
        R0 = R0 * R1 (SSFR);
        DM(0xC101, I7) = R0;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
