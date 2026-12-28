/* SHARC Lab g21k lane, original synthetic G4 relocation probe (2026-12-28).
 * Addend edges: 32-bit and 24-bit fields with large or wrapping constants.
 * Not a kernel; never run. */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, _priv;
.GLOBAL sync;
sync:
        R0 = DM(_priv + 0x7FFFFFFF);        /* T14, max positive 32-bit */
        R1 = DM(_priv - 0x80000000);        /* T14, min negative 32-bit */
        R2 = DM(_priv + 0xFFFFFFFF);        /* T14, = -1 mod 2^32 */
        R3 = DM(_priv + 0x100000000);       /* T14, 2^32 */
        I0 = _priv - 0x80000001;            /* T17, below -2^31 */
        JUMP ret_sync + 0x7FFFFF;           /* T8, max positive 24-bit */
        JUMP ret_sync - 0x800000;           /* T8, min negative 24-bit */
        JUMP ret_sync + 0xFFFFFF;           /* T8, = -1 mod 2^24 */
        JUMP ret_sync + 0x1000000;          /* T8, 2^24 */
        JUMP sync + 0x1000000;              /* T8 internal, 2^24 */
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
