! assembler lane: lab.obj.v1 addend limits (two's complement in the field width). Original source.
.SEGMENT /PM seg_sync;
.GLOBAL range_sync;
.EXTERN ret_sync, _priv;
range_sync:
        R0 = DM(_priv + 0x7FFFFFFF, I7);   ! type 3 max
        R1 = DM(_priv - 0x80000000, I7);   ! type 3 min
        R2 = _priv + 0x7FFFFFFF;           ! Type 17 max
        I2 = _priv - 0x80000000;           ! Type 17 min
        JUMP ret_sync + 0x7FFFFF;          ! type 2 max
        JUMP ret_sync - 0x800000;          ! type 2 min
        JUMP ret_sync (DB);
        NOP;
        NOP;
.ENDSEG;
