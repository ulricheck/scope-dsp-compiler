/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * TR forbids: data access in a Type 9 compute (Type 10 needs ELSE).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF LE JUMP (PC, 5), R1 = DM(I0, M0);
.ENDSEG;
