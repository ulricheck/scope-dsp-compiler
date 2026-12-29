/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: MODIFY (Ia, <data32>) (Type 19, excluded by PROBE-EXT).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I0, 3);
        MODIFY (I7, -1);
.ENDSEG;
