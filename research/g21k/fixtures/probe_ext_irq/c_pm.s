/* SHARC Lab g21k lane, original synthetic probe-ext IRQ (D-045) probe (2026-12-30).
 * neighbour: PM forms (G = 1; not P1).
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        PM(0x1234)=IMASK;
        PM(0x1,I8)=IRPTL;
        PM(0x1,I15)=IMASKP;
.ENDSEG;
