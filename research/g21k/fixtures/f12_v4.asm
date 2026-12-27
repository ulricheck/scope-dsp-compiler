! SHARC Lab original synthetic fixture f12: contract v0.4 forms (D-022).
! Original lab work (2026-12-27). Numeric absolute jump targets only, so no relocations.
.SEGMENT/PM seg_pmco;
! Type 8 direct jumps: every v0.4 condition, nondelayed and delayed.
IF EQ JUMP 0x9000;
IF EQ JUMP 0xFFFFFF (DB);
IF NE JUMP 0x8192;
IF NE JUMP 0x9ABC (DB);
IF LT JUMP 0x000000;
IF LT JUMP 0x800000 (DB);
IF GE JUMP 0xFFFFFF;
IF GE JUMP 0x123456 (DB);
IF LE JUMP 0x9ABC;
IF LE JUMP 0x9000 (DB);
IF GT JUMP 0x800000;
IF GT JUMP 0x8192 (DB);
IF TRUE JUMP 0x123456;
IF TRUE JUMP 0x000000 (DB);
JUMP 0x9005;
JUMP 0x9005 (DB);
! Fm = Fxm * Fym, Fa = Fxa +/- Fya: every bank index in every operand position.
F0 = F0 * F5, F8 = F10 + F15;
F15 = F1 * F6, F1 = F11 + F12;
F4 = F2 * F7, F12 = F8 + F13;
F9 = F3 * F4, F10 = F9 + F14;
F2 = F0 * F7, F14 = F10 + F12;
F11 = F1 * F6, F3 = F11 + F13;
F6 = F2 * F5, F0 = F8 + F14;
F13 = F3 * F4, F7 = F9 + F15;
F13 = F0 * F5, F7 = F10 - F15;
F6 = F1 * F6, F0 = F11 - F12;
F11 = F2 * F7, F3 = F8 - F13;
F2 = F3 * F4, F14 = F9 - F14;
F9 = F0 * F7, F10 = F10 - F12;
F4 = F1 * F6, F12 = F11 - F13;
F15 = F2 * F5, F1 = F8 - F14;
F0 = F3 * F4, F8 = F9 - F15;
! Fa = Fx + Fy, Fs = Fx - Fy: assorted registers, including F8-F15.
F0 = F2 + F3, F1 = F2 - F3;
F2 = F0 + F1, F3 = F0 - F1;
F15 = F13 + F12, F14 = F13 - F12;
F8 = F10 + F11, F9 = F10 - F11;
F4 = F7 + F15, F12 = F7 - F15;
F11 = F9 + F3, F5 = F9 - F3;
F6 = F14 + F0, F7 = F14 - F0;
F13 = F5 + F8, F10 = F5 - F8;
F1 = F0 + F1, F0 = F0 - F1;
F3 = F8 + F8, F2 = F8 - F8;
! Fm = Fxm * Fym, Fa = Fxa + Fya, Fs = Fxa - Fya: assorted registers.
F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;
F0 = F1 * F5, F8 = F9 + F13, F9 = F9 - F13;
F15 = F2 * F6, F14 = F10 + F14, F13 = F10 - F14;
F4 = F3 * F7, F5 = F11 + F15, F6 = F11 - F15;
F12 = F3 * F4, F0 = F8 + F15, F8 = F8 - F15;
F7 = F0 * F7, F11 = F11 + F12, F10 = F11 - F12;
F9 = F2 * F5, F1 = F10 + F13, F15 = F10 - F13;
F3 = F1 * F6, F13 = F9 + F14, F4 = F9 - F14;
! Conditional multifunction.
IF NE F2 = F0 * F4, F9 = F8 + F12;
IF EQ F3 = F1 * F6, F10 = F11 - F13;
IF LT F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;
IF GE F14 = F3 * F7, F15 = F10 + F12, F0 = F10 - F12;
IF LE F2 = F0 + F1, F3 = F0 - F1;
IF GT F12 = F13 + F14, F8 = F13 - F14;
IF NE F8 = F9 + F10, F11 = F9 - F10;
.ENDSEG;
