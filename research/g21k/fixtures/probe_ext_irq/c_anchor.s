/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * neighbour: the D-040 P1 ASTAT/STKY and v0.11 MODE1 words (anchors).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106)=ASTAT;
        DM(0xC106,I7)=STKY;
        DM(0xC106)=STKY;
        DM(0xC106,I0)=ASTAT;
        DM(0x1,I7)=ASTAT;
        DM(0x1,I7)=STKY;
        DM(0xC106)=MODE1;
        DM(0xC106,I7)=MODE1;
.ENDSEG;
