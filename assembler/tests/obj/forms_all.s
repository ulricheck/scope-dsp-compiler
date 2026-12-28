! assembler lane: lab.obj.v1 relocation forms (MODULE-PACKAGING.md s.3). Original synthetic source.
! Every relocated field form: Type 14 / Type 15 DM addresses and Type 17 data (type 3), Type 8
! absolute targets (type 2, extern or internal against sync), and PC-relative internal references
! (no relocation).
.SEGMENT /PM seg_sync;
.GLOBAL forms_sync;
.EXTERN ret_sync, input0, input1, _out0, _priv;
forms_sync:
        R0 = DM(input0, I7);            ! 0  Type 15 load, type 3 input0 + 0
        F1 = DM(input1 + 1, I7);        ! 1  Type 15 load F, addend 1
        DM(_out0, I7) = R0;             ! 2  Type 15 store
        DM(_out0 - 1, I6) = R1;         ! 3  Type 15 store, addend -1
        R2 = DM(_priv);                 ! 4  Type 14 load
        R3 = DM(_priv + 5);             ! 5  Type 14 load, addend 5
        DM(_priv + 0x10) = R3;          ! 6  Type 14 store, addend 16
        DM(_priv - 2) = F4;             ! 7  Type 14 store, addend -2 (field 0xFFFFFFFE)
        I3 = DM(_priv + 7);             ! 8  Type 14 DAG load
        DM(_priv + 8) = B3;             ! 9  Type 14 DAG store
        R5 = _priv;                     ! 10 Type 17 Rn
        I0 = _priv + 2;                 ! 11 Type 17 I
        B1 = _priv + 9;                 ! 12 Type 17 B
        L1 = _priv - 3;                 ! 13 Type 17 L, addend -3
        M2 = input0;                    ! 14 Type 17 M
        R6 = R5 + R2;                   ! 15 no relocation
loop:   JUMP (PC, skip);                ! 16 PC-relative internal: none
        CALL (PC, loop);                ! 17 none
        IF EQ JUMP (PC, skip), ELSE R7 = R6 - R5;   ! 18 Type 9: none
        LCNTR = 3, DO dend UNTIL LCE;   ! 19 Type 12 DO end: none
        R0 = R0 + R1;                   ! 20
dend:   R1 = R1 + R0;                   ! 21
skip:   JUMP loop;                      ! 22 Type 8 internal: type 2 sync + 16
        CALL forms_sync;                ! 23 Type 8 internal: sync + 0
        IF NE JUMP skip + 2 (DB);       ! 24 Type 8 internal, addend 24
        JUMP dend - 1;                  ! 25 Type 8 internal, sync + 20
        CALL ret_sync + 3;              ! 26 Type 8 extern, addend 3
        IF LT CALL ret_sync - 1;        ! 27 Type 8 extern, addend -1 (field 0xFFFFFF)
        JUMP ret_sync (DB);             ! 28 Type 8 extern: the module exit
        NOP;                            ! 29
        NOP;                            ! 30
.ENDSEG;
