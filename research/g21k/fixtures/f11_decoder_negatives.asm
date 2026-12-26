! SHARC Lab original synthetic fixture f11: assembly text for the words that the G1/G2
! fixtures (decoder/cases.tsv, integration/review_cases.tsv) list as `unsupported`,
! where the lab (this lane) reads the word as a documented non-mul_f32 instruction.
! Each line names the word it is expected to reproduce. Original lab work (2026-12-26).
.SEGMENT/PM seg_pmco;
F2 = F5 + F9;                                  ! 013e00081259
R2 = R5 * R9 (SSI);                            ! 013e00170259
IF EQ F2 = F5 * F9;                            ! 010000130259
IF NE F2 = F5 * F9;                            ! 012000130259
IF NOT BM F2 = F5 * F9;                        ! 013c00130259
F1 = F2 * F5, F9 = F10 + F13;                  ! 013e00581999
F2 = F5 * F9, R0 = DM(I0, M0), R0 = PM(I8, M8); ! 200000130259
NOP;                                           ! 000000000000
R2 = ABS R5;                                   ! canonical form of 013e00030259 (Ry=9 unused)
IF EQ F2 = F3 * F4;                            ! 010000130234
IF NOT BM F2 = F3 * F4;                        ! 013c00130234
F2 = F3 + F4;                                  ! 013e00081234
R0 = R0 * R4 (SSFR), R0 = R8 + R12;            ! 013e00440000
.ENDSEG;
