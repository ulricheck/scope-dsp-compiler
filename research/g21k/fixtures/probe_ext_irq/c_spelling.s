/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * neighbour: P1 IRQ stores in lower case with spaces.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        dm( 0xC106 ) = imask;
        dm( 0x1 , i7 ) = irptl;
        dm(0xc106,i0)=imaskp;
.ENDSEG;
