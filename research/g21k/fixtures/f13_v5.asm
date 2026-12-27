! SHARC Lab original synthetic fixture f13: contract v0.5 forms (D-023).
! Original lab work (2026-12-27). Linked at PM 0x9000 with fixtures/lab9000.ach.
! No label differences (g21k evaluates a forward label in an absolute expression as 0).
.SEGMENT/PM seg_pmco;
lb_far:
NOP;
! Type 8 PC-relative, numeric RELADDR: every v0.5 condition, nondelayed and delayed.
IF EQ JUMP (PC, 0);
IF NE JUMP (PC, 1);
IF LT JUMP (PC, -1);
IF GE JUMP (PC, 2);
IF LE JUMP (PC, -2);
IF GT JUMP (PC, 0x7FFFFF);
IF TRUE JUMP (PC, -0x800000);
IF EQ JUMP (PC, -0x800000) (DB);
IF NE JUMP (PC, 0x7FFFFF) (DB);
IF LT JUMP (PC, 2) (DB);
IF GE JUMP (PC, -2) (DB);
IF LE JUMP (PC, 1) (DB);
IF GT JUMP (PC, -1) (DB);
IF TRUE JUMP (PC, 0) (DB);
! Large positive and negative displacements, hex and decimal spellings.
IF EQ JUMP (PC, 0x123456);
IF NE JUMP (PC, -0x123456) (DB);
IF LT JUMP (PC, 4096) (DB);
IF GE JUMP (PC, -4096);
IF LE JUMP (PC, 0x400000);
IF GT JUMP (PC, -0x400000) (DB);
IF TRUE JUMP (PC, -8388608);
JUMP (PC, 8388607) (DB);
JUMP (PC, 0);
JUMP (PC, -1) (DB);
JUMP (PC, 0x7FFFFE);
JUMP (PC, -0x7FFFFF) (DB);
JUMP (PC, 32);
JUMP (PC, -33) (DB);
! Type 8 PC-relative to labels, backward and forward (lb_far = 0x9000, lf_far is the last word).
lb_back2:
NOP;
lb_back1:
NOP;
lb_self:
IF EQ JUMP (PC, lb_self);
IF NE JUMP (PC, lb_back1);
IF LT JUMP (PC, lb_back2) (DB);
IF GE JUMP (PC, lb_far) (DB);
IF LE JUMP (PC, lf_next);
lf_next:
IF GT JUMP (PC, lf_2) (DB);
NOP;
lf_2:
IF TRUE JUMP (PC, lf_far);
JUMP (PC, lf_far) (DB);
IF EQ JUMP (PC, lf_far) (DB);
IF NE JUMP (PC, lb_far);
IF LT JUMP (PC, lf_far);
IF GE JUMP (PC, lf_next) (DB);
IF LE JUMP (PC, lb_self) (DB);
IF GT JUMP (PC, lb_far);
IF TRUE JUMP (PC, lb_back1) (DB);
JUMP (PC, lb_back2);
JUMP (PC, lb_self) (DB);
! Fm = Fxm * Fym, Fm = Fxa +/- Fya (rn = ra, the ALU result is written).
F8 = F0 * F4, F8 = F8 + F12;
F8 = F0 * F4, F8 = F8 - F12;
F0 = F1 * F5, F0 = F9 + F13;
F0 = F1 * F5, F0 = F9 - F13;
F15 = F3 * F7, F15 = F11 + F15;
F15 = F3 * F7, F15 = F11 - F15;
F4 = F2 * F6, F4 = F10 + F14;
F4 = F2 * F6, F4 = F10 - F14;
F12 = F0 * F7, F12 = F8 + F12;
F1 = F1 * F4, F1 = F8 - F13;
F10 = F3 * F5, F10 = F10 + F15;
F7 = F2 * F4, F7 = F11 - F12;
IF NE F2 = F0 * F4, F2 = F8 + F12;
IF LT F9 = F1 * F6, F9 = F11 - F13;
! Fm = Fxm * Fym, Fm = Fxa + Fya, Fs = Fxa - Fya (rn = ra).
F9 = F0 * F4, F9 = F8 + F12, F10 = F8 - F12;
F0 = F1 * F5, F0 = F9 + F13, F1 = F9 - F13;
F15 = F3 * F7, F15 = F11 + F15, F14 = F11 - F15;
F6 = F2 * F6, F6 = F10 + F14, F5 = F10 - F14;
F12 = F3 * F4, F12 = F8 + F15, F8 = F8 - F15;
IF EQ F11 = F2 * F4, F11 = F10 + F13, F12 = F10 - F13;
! Fm = Fxm * Fym, Fa = Fxa + Fya, Fm = Fxa - Fya (rn = rs).
F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12;
F0 = F1 * F5, F1 = F9 + F13, F0 = F9 - F13;
F15 = F3 * F7, F14 = F11 + F15, F15 = F11 - F15;
F5 = F2 * F6, F6 = F10 + F14, F5 = F10 - F14;
F13 = F0 * F7, F2 = F8 + F12, F13 = F8 - F12;
IF GE F3 = F1 * F6, F4 = F9 + F14, F3 = F9 - F14;
lf_far:
NOP;
.ENDSEG;
