! assembler lane: lab.obj.v1 symbol spelling and the extern list. Original synthetic source.
! Symbols are case-insensitive; a relocation names the extern as first declared. The externs list
! holds every declared .EXTERN (used or not) in ascending byte order. No .SEGMENT directive.
.GLOBAL Case_Sync;
.EXTERN zeta, Alpha;
.EXTERN _unused, ret_sync;
.extern ALPHA;
Case_Sync:
        R0 = DM(ALPHA, I7);
        r1 = dm(Zeta + 4);
        i4 = alpha - 4;
        jump RET_SYNC (db);
        nop;
        nop;
