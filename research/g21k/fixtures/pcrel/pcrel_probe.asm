! SHARC Lab original probe p01 (2026-12-27): what g21k encodes for PC-relative label references.
! Linked with fixtures/a8/a8_lab.ach (seg_sync at 0x9000) and a8_ret_sync.asm (ret_sync at 0x8192).
.SEGMENT /PM seg_sync;
.EXTERN ret_sync;
start:
NOP;
JUMP (PC, fwd);
JUMP (PC, fwd) (DB);
IF EQ JUMP (PC, back);
CALL (PC, fwd);
JUMP (PC, ret_sync) (DB);
JUMP (PC, fwd + 1);
fwd:
NOP;
JUMP (PC, start);
JUMP (PC, fwd);
back:
NOP;
JUMP (PC, back);
JUMP (PC, 3);
JUMP (PC, -3);
JUMP (PC, fwd - start);
JUMP (PC, back - fwd2);
IF EQ JUMP (PC, fwd2), ELSE R0 = R1 + R2;
IF NE JUMP (PC, start), ELSE R0 = R1 + R2;
IF EQ JUMP (PC, fwd2), ELSE R0 = DM(I0, M0);
IF NE JUMP (PC, start), ELSE R0 = DM(I0, M0);
DO fwd2 UNTIL LCE;
LCNTR = 4, DO fwd2 UNTIL LCE;
NOP;
fwd2:
NOP;
.ENDSEG;
