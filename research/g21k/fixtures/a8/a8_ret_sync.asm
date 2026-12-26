! SHARC Lab g21k lane: original link stub for A8 sharc-kc output (not A8's file).
! Places a synthetic ret_sync label at PM 0x8192, the A8 default from
! research/llvm/MEMORY-MODEL.md and integration/kernels/GAIN.md.
.SEGMENT /PM seg_ret;
.GLOBAL ret_sync;
ret_sync:
        NOP;
.ENDSEG;
