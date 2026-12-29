/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: reladdr24 -0x800001.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DO (PC, -8388609) UNTIL NE;
.ENDSEG;
