/* SHARC Lab T3 round 5 probe (original): the interrupt registers, read-only (D-045), at the post-reset baseline: t5_irq runs first among the round 5 probes, after t3_fix (no probe-ext form, no overflow).
 * Outputs: MODE1 (IRPTEN bit 12, NESTM bit 11), IMASK, IRPTL, IMASKP, STKY, and input0 echoed (shows the row ran).
 * Every access is a store of a register to the module's own output words: no system register is written.
 * Uses --probe-ext (P1: IMASK, IRPTL, IMASKP, STKY); the MODE1 store is a contract form (mode1_store).
 */
.SEGMENT /PM seg_sync;
.EXTERN ret_sync, input0, _out0, _out1, _out2, _out3, _out4, _out5;
.GLOBAL t5_irq_sync;
t5_irq_sync:
        R0 = DM(input0, I7);
        DM(_out0, I7) = MODE1;
        DM(_out1, I7) = IMASK;
        DM(_out2, I7) = IRPTL;
        DM(_out3, I7) = IMASKP;
        JUMP ret_sync (DB);
        DM(_out4, I7) = STKY;
        DM(_out5, I7) = R0;
.ENDSEG;
