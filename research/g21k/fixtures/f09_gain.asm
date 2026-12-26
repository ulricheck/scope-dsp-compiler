! SHARC Lab original synthetic fixture f09: the five instructions of integration/kernels/GAIN.md
! (lab-authored G3 gain kernel), in listing order PM 0x9000..0x9004. All operands are literals,
! so the words are position-independent (no relocation).
.SEGMENT/PM seg_pmco;
R0 = DM(0xC100, I7);
R1 = DM(0xC102, I7);
JUMP 0x8192 (DB);
R2 = R0 * R1 (SSFR);
DM(0xC104, I7) = R2;
.ENDSEG;
