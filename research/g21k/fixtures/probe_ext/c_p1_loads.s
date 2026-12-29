/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: P1 loads (excluded by PROBE-EXT), Type 14 / Type 15.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        ASTAT=DM(0xC106);
        STKY=DM(0xC106,I7);
        CURLCNTR=DM(0xC106);
        LCNTR=DM(0xC106,I2);
.ENDSEG;
