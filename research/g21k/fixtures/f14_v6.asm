! SHARC Lab original synthetic fixture f14: contract v0.6 forms (D-024).
! Original lab work (2026-12-27). Linked at PM 0x9000 with fixtures/lab9000.ach.
! Calls (Type 8 direct and PC-relative), Type 9 PC-relative with compute, Type 11 returns.
! Type 9 label targets stay within 6-bit range of the branch (-32..31 words).
.SEGMENT/PM seg_pmco;
lb_far:
NOP;
! Type 8 direct CALL to a numeric address: every v0.3 condition, nondelayed and delayed.
CALL 0x9000;
IF EQ CALL 0x9001;
IF NE CALL 0x00A000;
IF LT CALL 0x000000;
IF GE CALL 0xFFFFFF;
IF LE CALL 0x123456;
IF GT CALL 0x8192;
CALL 0x9000 (DB);
IF EQ CALL 0xFFFFFF (DB);
IF NE CALL 0x000000 (DB);
IF LT CALL 0x8192 (DB);
IF GE CALL 0x654321 (DB);
IF LE CALL 0x9002 (DB);
IF GT CALL 0x00A000 (DB);
IF TRUE CALL 0x9003;
! Type 8 direct CALL to labels (absolute address after linking).
CALL lb_far;
IF NE CALL lb_far (DB);
IF GT CALL lf_far;
CALL lf_far (DB);
! Type 8 PC-relative CALL, numeric RELADDR: every condition, nondelayed and delayed.
CALL (PC, 0);
IF EQ CALL (PC, 1);
IF NE CALL (PC, -1);
IF LT CALL (PC, 2);
IF GE CALL (PC, -2);
IF LE CALL (PC, 0x7FFFFF);
IF GT CALL (PC, -0x800000);
CALL (PC, 3) (DB);
IF EQ CALL (PC, -0x800000) (DB);
IF NE CALL (PC, 0x7FFFFF) (DB);
IF LT CALL (PC, -3) (DB);
IF GE CALL (PC, 4096) (DB);
IF LE CALL (PC, -4096) (DB);
IF GT CALL (PC, 0x123456) (DB);
IF TRUE CALL (PC, 32);
CALL (PC, -33) (DB);
! Type 8 PC-relative CALL to labels, backward and forward.
lb_c2:
NOP;
lb_c1:
CALL (PC, lb_c1);
IF EQ CALL (PC, lb_c2);
IF NE CALL (PC, lb_far) (DB);
IF LT CALL (PC, lf_c1) (DB);
NOP;
lf_c1:
IF GE CALL (PC, lf_far);
CALL (PC, lf_far) (DB);
! Type 9 JUMP (PC, n), compute: TRUE, nondelayed and delayed, offset range ends.
JUMP (PC, 0), F0 = F1 * F2;
JUMP (PC, 1), F3 = F4 + F5;
JUMP (PC, -1), F6 = F7 - F8;
JUMP (PC, 31), F9 = PASS F10;
JUMP (PC, -32), COMP(F11, F12);
JUMP (PC, 2), R1 = R2 + R3;
JUMP (PC, -2), F2 = F0 * F4, F9 = F8 + F12;
JUMP (PC, 5), F2 = F0 + F1, F3 = F0 - F1;
JUMP (PC, 0) (DB), F13 = F14 * F15;
JUMP (PC, 31) (DB), F0 = F0 + F3;
JUMP (PC, -32) (DB), F0 = PASS F1;
JUMP (PC, 7) (DB), F12 = F3 * F4, F0 = F8 - F15;
JUMP (PC, -7) (DB), R4 = R5 + R6;
IF TRUE JUMP (PC, 3), F1 = F2 - F3;
! Type 9 CALL (PC, n), compute: TRUE, nondelayed and delayed.
CALL (PC, 0), F0 = F0 + F3;
CALL (PC, 31), F0 = F0 * F1;
CALL (PC, -32), F5 = PASS F6;
CALL (PC, 4), COMP(F0, F3);
CALL (PC, 1) (DB), F7 = F8 - F9;
CALL (PC, -1) (DB), R7 = R8 + R9;
CALL (PC, 31) (DB), F1 = F3 * F7, F10 = F11 + F14;
CALL (PC, -32) (DB), F4 = F5 + F6, F7 = F5 - F6;
! Type 9 IF cond JUMP/CALL (PC, n), ELSE compute: every condition except TRUE.
IF EQ JUMP (PC, 0), ELSE F0 = F1 * F2;
IF NE JUMP (PC, 31), ELSE F0 = F0 + F1;
IF LT JUMP (PC, -32), ELSE F3 = F4 - F5;
IF GE JUMP (PC, 1), ELSE F0 = PASS F3;
IF LE JUMP (PC, -1), ELSE COMP(F6, F7);
IF GT JUMP (PC, 2), ELSE R1 = R1 + R2;
IF EQ JUMP (PC, -2) (DB), ELSE F2 = F0 * F4, F9 = F8 - F12;
IF NE JUMP (PC, 9) (DB), ELSE F2 = F0 + F1, F3 = F0 - F1;
IF LT JUMP (PC, 31) (DB), ELSE F8 = F9 * F10;
IF GE JUMP (PC, -32) (DB), ELSE F11 = F12 + F13;
IF LE JUMP (PC, 3) (DB), ELSE F14 = PASS F15;
IF GT JUMP (PC, -3) (DB), ELSE R10 = R11 + R12;
IF EQ CALL (PC, 31), ELSE F0 = PASS F1;
IF NE CALL (PC, -32), ELSE F0 = F0 * F1;
IF LT CALL (PC, 5), ELSE R3 = R4 + R5;
IF GE CALL (PC, -5), ELSE COMP(F1, F2);
IF LE CALL (PC, 0) (DB), ELSE F6 = F7 + F8;
IF GT CALL (PC, 31) (DB), ELSE F9 = F10 - F11;
IF EQ CALL (PC, -32) (DB), ELSE F0 = F3 * F5, F8 = F9 + F13;
IF NE CALL (PC, 1) (DB), ELSE F12 = F13 + F14, F15 = F13 - F14;
! Type 9 with label targets (backward and forward within range).
lb_9b:
NOP;
lb_9a:
JUMP (PC, lb_9a), F0 = F1 + F2;
JUMP (PC, lb_9b) (DB), F0 = F0 * F1;
CALL (PC, lb_9b), F3 = PASS F2;
IF GT JUMP (PC, lb_9a), ELSE F0 = PASS F3;
IF NE JUMP (PC, lb_9b) (DB), ELSE F0 = F0 + F1;
IF LE CALL (PC, lf_9a), ELSE R2 = R2 + R3;
CALL (PC, lf_9a) (DB), F1 = F2 - F3;
JUMP (PC, lf_9b), COMP(F0, F1);
NOP;
lf_9a:
IF EQ CALL (PC, lf_9b) (DB), ELSE F4 = F5 * F6;
lf_9b:
JUMP (PC, lf_9b) (DB), F7 = F8 + F9;
! Type 11 RTS: plain, delayed, every condition.
RTS;
RTS (DB);
IF EQ RTS;
IF NE RTS (DB);
IF LT RTS;
IF GE RTS (DB);
IF LE RTS;
IF GT RTS (DB);
IF TRUE RTS;
! Type 11 RTS with parallel compute (TRUE) and with ELSE compute.
RTS, F0 = F0 * F1;
RTS (DB), F0 = F0 * F1;
RTS, F0 = F0 + F3;
RTS (DB), F2 = F3 - F4;
RTS, F5 = PASS F6;
RTS (DB), COMP(F0, F3);
RTS, R1 = R1 + R2;
RTS (DB), F2 = F0 * F4, F9 = F8 + F12;
RTS, F2 = F0 + F1, F3 = F0 - F1;
IF EQ RTS, ELSE F0 = F1 * F2;
IF NE RTS (DB), ELSE F0 = F0 + F1;
IF LT RTS, ELSE F3 = F4 - F5;
IF GE RTS (DB), ELSE F0 = PASS F3;
IF LE RTS, ELSE COMP(F6, F7);
IF GT RTS, ELSE F0 = PASS F3;
IF GT RTS (DB), ELSE R4 = R5 + R6;
IF EQ RTS, ELSE F12 = F3 * F4, F0 = F8 + F15;
IF NE RTS (DB), ELSE F2 = F0 + F1, F3 = F0 - F1;
lf_far:
NOP;
.ENDSEG;
