/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * TR forbids: IF on Type 15.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF NE DM(0x1,I7)=IRPTL;
.ENDSEG;
