/* SHARC Lab g21k lane, original synthetic contract v0.11 MODE1-store probe (2026-12-28).
 * TR forbids: Type 15 has no COND field; Type 4 takes only a dreg.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF EQ DM(5,I7)=MODE1;
.ENDSEG;
