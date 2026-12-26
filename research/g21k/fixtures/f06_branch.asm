! SHARC Lab original synthetic fixture f06: jumps, calls, returns, loops (label-relative).
! Label targets are section-relative; the object carries a relocation for them.
! Original lab work (2026-12-26).
.SEGMENT/PM seg_pmco;
start:
JUMP target;
JUMP target (DB);
IF EQ JUMP target;
IF NE JUMP target (DB);
JUMP (PC, 4);
JUMP (PC, -2) (DB);
CALL target;
CALL target (DB);
JUMP 0x8192 (DB);
JUMP 0x8192;
JUMP (M8, I8);
IF LT JUMP (M9, I9) (DB);
RTS;
RTS (DB);
IF GT RTS;
RTI;
RTI (DB);
JUMP target (LA);
JUMP target (CI);
IF EQ JUMP (M8, I8), ELSE R0 = R1 + R2;
target:
NOP;
DO end UNTIL LCE;
LCNTR = 10, DO end UNTIL LCE;
NOP;
end:
NOP;
DO (PC, 3) UNTIL EQ;
CJUMP target (DB);
CJUMP (PC, 2) (DB);
RFRAME;
.ENDSEG;
