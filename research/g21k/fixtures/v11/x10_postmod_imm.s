/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * TR has no ureg postmodify with an immediate (DM(Ia,<data>) = ureg).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(I7,0xC106)=MODE1;
.ENDSEG;
