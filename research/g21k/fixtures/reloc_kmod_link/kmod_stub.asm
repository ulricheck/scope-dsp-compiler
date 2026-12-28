! SHARC Lab g21k lane: original link stub for sharc-kc --module outputs (not a loader).
! PM (seg_ret): ret_sync 0x8192. DM (seg_ext at 0xC000), double-buffered pairs:
! input<i> = 0xC000 + 2i, _out<j> = 0xC010 + 2j (i, j = 0..7), then _priv = 0xC020 (512 words).
.SEGMENT /PM seg_ret;
.GLOBAL ret_sync;
ret_sync:
        NOP;
.ENDSEG;
.SEGMENT /DM seg_ext;
.GLOBAL input0, input1, input2, input3, input4, input5, input6, input7, _out0, _out1, _out2, _out3, _out4, _out5, _out6, _out7, _priv;
.VAR input0[2];
.VAR input1[2];
.VAR input2[2];
.VAR input3[2];
.VAR input4[2];
.VAR input5[2];
.VAR input6[2];
.VAR input7[2];
.VAR _out0[2];
.VAR _out1[2];
.VAR _out2[2];
.VAR _out3[2];
.VAR _out4[2];
.VAR _out5[2];
.VAR _out6[2];
.VAR _out7[2];
.VAR _priv[512];
.ENDSEG;
