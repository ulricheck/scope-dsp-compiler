/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * no such register M16.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        MODIFY (I0, M16);
.ENDSEG;
