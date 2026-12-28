/* SHARC Lab module lane T2b kernel labmode1 (original; D-033, DOMAIN_V11 s.6 HV-mode1bits).
 * Reads MODE1 back: one sync output _out0 = mode1 (i32), no inputs, no params, no private words.
 * Contract v0.11 mode1_store (Type 15, G = DM, D = write, UREG MODE1 0x7B, DOMAIN_V11 s.1/s.4).
 * Not run on hardware; T2b needs the owner's go-ahead (D-033).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, _out0;
.GLOBAL labmode1_sync;
labmode1_sync:
        DM(_out0, I7) = MODE1;              /* T15 v0.11: store MODE1 to the sync slot half I7 */
        JUMP ret_sync (DB);                 /* T8 exit */
        NOP;                                /* delay slot */
        NOP;                                /* delay slot */
.ENDSEG;
