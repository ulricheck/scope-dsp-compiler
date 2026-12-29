/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * neighbour: the v0.11 mode1_store words (anchor to v11_mode1_words.tsv).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        DM(0xC106)=MODE1;
        DM(0xC106,I7)=MODE1;
        DM(0xC106)=ASTAT;
.ENDSEG;
