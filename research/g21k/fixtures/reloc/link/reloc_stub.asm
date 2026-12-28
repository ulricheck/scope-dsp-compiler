! SHARC Lab g21k lane: original link stub for the G4 relocation probes (not a loader).
! PM (seg_ret): ret_sync 0x8192, ext_fn 0x8193.
! DM (seg_ext at 0xC000), double-buffered pairs: input<i> = 0xC000 + 2i (i = 0..7),
! _out<j> = 0xC010 + 2j (j = 0..3), then _priv = 0xC018 (64 words).
.SEGMENT /PM seg_ret;
.GLOBAL ret_sync, ext_fn;
ret_sync:
        NOP;
ext_fn:
        RTS;
.ENDSEG;
.SEGMENT /DM seg_ext;
.GLOBAL input0, input1, input2, input3, input4, input5, input6, input7;
.GLOBAL _out0, _out1, _out2, _out3, _priv;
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
.VAR _priv[64];
.ENDSEG;
