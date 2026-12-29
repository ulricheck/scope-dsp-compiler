/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: reladdr6 0x100 with a compute.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF LT JUMP (PC, 0x100), F1 = F2 + F3;
.ENDSEG;
