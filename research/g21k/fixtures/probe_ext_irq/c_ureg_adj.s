/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * neighbour: adjacent Table A-9 group 7 codes (not in P1).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106)=USTAT1;
        DM(0xC106)=MODE2;
        DM(0x1,I7)=USTAT2;
.ENDSEG;
