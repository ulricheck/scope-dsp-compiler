/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * neighbour: IMASK/IRPTL/IMASKP loads (not P1: PROBE-EXT excludes loads).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IMASK=DM(0xC106);
        IRPTL=DM(0xC106);
        IMASKP=DM(0xC106);
        IMASK=DM(0x1,I7);
        IRPTL=DM(0x1,I7);
        IMASKP=DM(0x1,I7);
.ENDSEG;
