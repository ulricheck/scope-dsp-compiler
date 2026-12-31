"""The oracle's own 48-bit encoder for the forms of contract v0.17 (DOMAIN_V17 section 1).

Written from the manual only (nothing under decoder/, assembler/, machine/ or research/g21k was read):
- Type 14, TR p. A-63 (the opcode figure): 47:45 000, 44:42 100, G 41, D 40, UREG 39:32, ADDR 31:0 (upper 8 bits
  31:24, lower 24 bits 23:0);
- Type 18, TR p. A-72 (the opcode figure): 47:45 000, 44:40 10100, BOP 39:37, bit 36 blank, SREG 35:32, DATA 31:0;
- Table A-5, TR p. A-19: BOP 000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR; TR p. A-21: G 0 DAG1 or data
  memory / 1 DAG2 or program memory; TR p. A-20: DMD 0 read / 1 write (read here for D, as in DOMAIN_V11);
  TR p. A-22: SREG "System Register code 0-15 (see Universal Register Codes on page A-24)";
- Universal register codes (section from TR p. A-24; Table A-9 on p. A-26): the system registers are the column
  bits 7654 = 0111, rows 3210: USTAT1 0000, USTAT2 0001, IRPTL 1001, MODE2 1010, MODE1 1011, ASTAT 1100,
  IMASK 1101, STKY 1110, IMASKP 1111. UREG MODE1 = 0111 1011 = 0x7B. SREG (4 bits, 0-15) is read as the row code
  3210 of that column: MODE1 = 1011 = 0xB (a reading; the g21k lane's asm21k words are the check, DOMAIN_V17
  section 1).

Consistency: type14(0, 1, 0x7B, 0xC106) = 117b0000c106, the asm21k word for DM(0xC106) = MODE1 recorded in
STATUS.md (g21k f179cf8, OBS).

`words()` lists each form with the expected lab::v17::decode outcome: "ok" with the logical Instruction (the
program-word encoding of lab.v13ops.v1) or "unsupported".
"""
UREG_SYS = {"USTAT1": 0x70, "USTAT2": 0x71, "IRPTL": 0x79, "MODE2": 0x7A, "MODE1": 0x7B, "ASTAT": 0x7C,
            "IMASK": 0x7D, "STKY": 0x7E, "IMASKP": 0x7F}
SREG = {k: v & 0xF for k, v in UREG_SYS.items()}
BOP = {"SET": 0b000, "CLR": 0b001, "TGL": 0b010, "TST": 0b100, "XOR": 0b101}
M32 = 0xFFFFFFFF


def type14(g, d, ureg, addr):
    return (0b000 << 45) | (0b100 << 42) | (g << 41) | (d << 40) | (ureg << 32) | (addr & M32)


def type18(bop, sreg, data):
    return (0b000 << 45) | (0b10100 << 40) | (bop << 37) | (sreg << 32) | (data & M32)


DEFAULT = {"op": "nop", "cond": "always", "rn": 0, "rx": 0, "ry": 0, "ra": 0, "rs": 0, "rxa": 0, "rya": 0, "ireg": 0,
           "mreg": 0, "imm": 0, "dag": "none", "cop": "nop", "else": False, "delayed": False, "count": 0}


def ins(**kw):
    w = dict(DEFAULT)
    for k, v in kw.items():
        if k not in w:
            raise ValueError(k)
        w[k] = v
    return w


LOAD_ADDRS = (0x0000C000, 0x00000000, 0x0000C3FF, 0x12345678, 0xFFFFFFFF)
MASKS = (0x00010000, 0x00000000, 0x00008000, 0x00010001, 0x00020000, 0xFFFFFFFF, 0x000014FC)


def words():
    """-> [(form, text, word48, decode, logical instruction or None)]."""
    out = []
    for a in LOAD_ADDRS:
        out.append(("type14_mode1_load", f"MODE1 = DM(0x{a:08X});", type14(0, 0, 0x7B, a), "ok",
                    ins(op="mode1_load_abs", imm=a)))
    for a in (0x0000C106, 0x0000C000):
        out.append(("type14_mode1_store", f"DM(0x{a:08X}) = MODE1;", type14(0, 1, 0x7B, a), "ok",
                    ins(op="mode1_store_abs", imm=a)))
    out.append(("type14_mode1_load_pm", "MODE1 = PM(0x009000);", type14(1, 0, 0x7B, 0x9000), "unsupported", None))
    out.append(("type14_mode1_store_pm", "PM(0x009000) = MODE1;", type14(1, 1, 0x7B, 0x9000), "unsupported", None))
    for r in ("MODE2", "ASTAT", "STKY", "IMASK", "USTAT1"):
        out.append(("type14_sysreg_load", f"{r} = DM(0x0000C000);", type14(0, 0, UREG_SYS[r], 0xC000), "unsupported",
                    None))
    for op, name in (("bit_set_mode1", "SET"), ("bit_clr_mode1", "CLR")):
        for m in MASKS:
            out.append((f"type18_{name.lower()}_mode1", f"BIT {name} MODE1 0x{m:08X};",
                        type18(BOP[name], SREG["MODE1"], m), "ok", ins(op=op, imm=m)))
    for name in ("TGL", "TST", "XOR"):
        out.append((f"type18_{name.lower()}_mode1", f"BIT {name} MODE1 0x00010000;",
                    type18(BOP[name], SREG["MODE1"], 0x10000), "unsupported", None))
    for name in ("SET", "CLR"):
        for r in ("MODE2", "ASTAT", "STKY", "IMASK", "USTAT1"):
            out.append((f"type18_{name.lower()}_sysreg", f"BIT {name} {r} 0x00010000;",
                        type18(BOP[name], SREG[r], 0x10000), "unsupported", None))
    for bop in (0b011, 0b110, 0b111):
        out.append(("type18_bop_undefined", f"(Type 18, BOP {bop:03b}, SREG MODE1, DATA 0x00010000)",
                    type18(bop, SREG["MODE1"], 0x10000), "unsupported", None))
    return out


def field(word, hi, lo):
    return (word >> lo) & ((1 << (hi - lo + 1)) - 1)
