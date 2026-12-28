! assembler lane: lab.obj.v1 symbol spelling and the extern list. Original synthetic source.
! Symbols are case-insensitive; a relocation names the extern as first declared. The externs list
! holds only the referenced declared names in ascending byte order (G4-A1 Q-G4-8): _unused is
! declared and left out. No .SEGMENT directive.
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
