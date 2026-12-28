/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * TR forbids: addr32 / data32 above 2^32 (not the saturating 2^32 itself).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0x10000C106)=MODE1;
        DM(0x10000C106,I7)=MODE1;
.ENDSEG;
