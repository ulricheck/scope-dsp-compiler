/* SHARC Lab g21k lane, original synthetic probe-ext (D-040) probe (2026-12-29).
 * P2 IF LE JUMP (PC, n), <compute> (Type 9), cop set and bounds.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.GLOBAL sync;
sync:
        IF LE JUMP (PC, 5), F1 = F2 + F3;
        IF LE JUMP (PC, 5), R1 = R2 + R3;
        IF LE JUMP (PC, 5), R1 = LSHIFT R2 BY R3;
        IF LE JUMP (PC, 5), F4 = F5 * F6;
        IF LE JUMP (PC, -32), R1 = R2 + R3;
        IF LE JUMP (PC, 31), F1 = F2 + F3;
        IF LE JUMP (PC, 0), R1 = LSHIFT R2 BY R3;
        IF LE JUMP (PC, 0x1F), R1 = R2 + R3;
.ENDSEG;
