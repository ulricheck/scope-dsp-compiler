/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: P1 in lower case with spaces.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        dm( 0xC106 ) = astat;
        dm( 0xC106 , i3 ) = stky;
        dm(0xc106,i0)=curlcntr;
        dm(0xC106)=lcntr;
.ENDSEG;
