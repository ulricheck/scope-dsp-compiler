! SHARC Lab original synthetic fixture f02: Fn = Fx * Fy (multiplier, floating point).
! Register triples chosen to cover every row of decoder/cases.tsv and integration/review_cases.tsv
! plus conditional forms. Original lab work (2026-12-26).
.SEGMENT/PM seg_pmco;
F0 = F1 * F2;
F2 = F5 * F9;
F12 = F3 * F14;
F0 = F1 * F15;
F15 = F14 * F0;
F7 = F8 * F6;
F10 = F13 * F4;
F4 = F4 * F11;
F6 = F1 * F1;
F3 = F3 * F3;
F11 = F10 * F11;
F2 = F3 * F4;
F13 = F7 * F11;
F15 = F15 * F15;
IF EQ F0 = F1 * F2;
IF NE F5 = F6 * F7;
IF NOT LCE F8 = F9 * F10;
.ENDSEG;
