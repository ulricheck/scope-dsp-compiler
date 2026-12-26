! SHARC Lab original synthetic fixture f08: multifunction compute and compute with parallel transfers.
! Original lab work (2026-12-26).
.SEGMENT/PM seg_pmco;
F0 = F3 * F7, F8 = F11 + F15;
F1 = F2 * F5, F10 = F9 - F13;
F0 = F1 * F4, F8 = F8 + F12, F9 = F8 - F12;
R0 = R3 * R7 (SSFR), R8 = R11 + R15;
R0 = R3 * R7 (SSFR), R8 = R11 - R15;
MRF = MRF + R3 * R7 (SSF), R8 = R11 + R15;
F2 = F0 * F4, F12 = MAX (F8, F12);
F2 = F0 * F4, F12 = MIN (F8, F12);
F0 = F1 * F4, F8 = F9 + F12, F2 = DM(I0, M0), F3 = PM(I8, M8);
F0 = F1 + F2, DM(I1, M1) = F3, PM(I9, M9) = F4;
.ENDSEG;
