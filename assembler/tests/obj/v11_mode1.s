! assembler lane: contract v0.11 (D-033) MODE1 stores in lab.obj.v1. Original synthetic source,
! shaped like the T2b read-back module: store MODE1 through the output pointer, then exit.
!   word 0  DM(_out0, I7) = MODE1      Type 15, type 3 reloc _out0 + 0
!   word 1  DM(_out0 + 1) = MODE1      Type 14, type 3 reloc _out0 + 1
!   word 2  DM(_Out1 - 4, I0) = mode1  Type 15, type 3 reloc _out1 - 4 (spelling as declared)
!   word 3  DM(0xC106) = MODE1         Type 14, literal: no relocation
!   word 4  DM(0xC106, I7) = MODE1     Type 15, literal: no relocation
!   word 5  DM(_out0 + 0x7FFFFFFF, I1) = MODE1   type 3 addend 2^31 - 1
!   word 6  DM(_out0 - 0x80000000, I2) = MODE1   type 3 addend -2^31
!   word 7  DM(_out0, I7) = R1         the R-register store of the same form, type 3 reloc _out0
!   word 8  JUMP ret_sync (DB)         type 2 reloc ret_sync
.SEGMENT /PM seg_sync;
.GLOBAL t2b_sync;
.EXTERN _out0, _out1, ret_sync;
t2b_sync:
        DM(_out0, I7) = MODE1;
        DM(_out0 + 1) = MODE1;
        DM(_Out1 - 4, I0) = mode1;
        DM(0xC106) = MODE1;
        DM(0xC106, I7) = MODE1;
        DM(_out0 + 0x7FFFFFFF, I1) = MODE1;
        DM(_out0 - 0x80000000, I2) = MODE1;
        DM(_out0, I7) = R1;
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
