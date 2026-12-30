"""The oracle's own 48-bit encoder for the condition-field forms of contract v0.16 (DOMAIN_V16 section 2).

Written from the manuals only (nothing under decoder/, assembler/, machine/ or research/g21k was read):
- condition codes: UM Table 3-4, pp. 3-13...3-15 (0 EQ, 1 LT, 2 LE, 7 SV, 8 SZ, 16 NE, 17 GE, 18 GT, 23 NOT SV,
  24 NOT SZ, 31 TRUE / FOREVER; "Numbers 16 through 30 are the compliments of numbers 0 through 14");
- layouts: TR Appendix A (rev 2.0): Type 2 p. A-32 (47:45 000, 44:40 00001, COND 37:33, COMPUTE 22:0); Type 3
  p. A-34 (47:45 010, U 44, I 43:41, M 40:38, COND 37:33, G 32, D 31, UREG 30:23, COMPUTE 22:0); Type 8 pp. A-46 /
  A-47 (44:40 00110 direct / 00111 PC-relative, B 39, A 38, COND 37:33, J 26, CI 24, ADDR / RELADDR 23:0); Type 9
  PC-relative p. A-50 (44:40 01001, B 39, A 38, COND 37:33, RELADDR 32:27, J 26, E 25, CI 24, COMPUTE 22:0);
  Type 11 p. A-56 (44:40 01010, COND 37:33, J 26, E 25, LR 24, COMPUTE 22:0); Type 13 p. A-60 (44:40 01110, TERM
  37:33, RELADDR 23:0); Type 6 without data access: the contract's layout (DOMAIN_V10 section 1: 47:40 000 00010,
  COND 37:33, DATAEX 30:27, SHIFTOP 21:16 = OPCODE[7:2], DATA 15:8, RN 7:4, RX 3:0);
- Table A-5 (pp. A-19...A-23): B 0 jump / 1 call, J 0 nondelayed / 1 delayed, E 1 ELSE, U 1 postmodify,
  G 0 data memory, D 0 read / 1 write (as DMD); Table A-9 p. A-26: UREG R0-R15 = 0x00-0x0F;
- compute field (TR p. B-2): bit 22 = 0, CU 21:20 (00 ALU, 10 shifter), OPCODE 19:12, RN 11:8, RX 7:4, RY 3:0;
  opcodes Rn = Rx + Ry 0000 0001 (TR p. B-4), LSHIFT 0000 0000 (TR p. B-63).

`words()` lists each form with the conditions TRUE, EQ, SZ, NOT SZ (and controls) and the expected lab::v16::decode
outcome: "ok" with the logical Instruction (the program-word encoding of lab.v13ops.v1) or "unsupported".
"""
COND = {"eq": 0, "lt": 1, "le": 2, "sv": 7, "sz": 8, "ne": 16, "ge": 17, "gt": 18, "not_sv": 23, "not_sz": 24,
        "always": 31}
TEXT = {"eq": "EQ", "lt": "LT", "le": "LE", "sv": "SV", "sz": "SZ", "ne": "NE", "ge": "GE", "gt": "GT",
        "not_sv": "NOT SV", "not_sz": "NOT SZ", "always": "TRUE"}
M24 = (1 << 24) - 1


def compute(cu, opcode, rn, rx, ry):
    return (cu << 20) | (opcode << 12) | (rn << 8) | (rx << 4) | ry


ADD_R2 = compute(0b00, 0b00000001, 2, 2, 3)        # R2 = R2 + R3
LSHIFT_R4 = compute(0b10, 0b00000000, 4, 1, 2)     # R4 = LSHIFT R1 BY R2


def type2(cond, comp):
    return (0b000 << 45) | (0b00001 << 40) | (COND[cond] << 33) | comp


def type3(cond, u, i, m, g, d, ureg, comp=0):
    return (0b010 << 45) | (u << 44) | (i << 41) | (m << 38) | (COND[cond] << 33) | (g << 32) | (d << 31) \
        | (ureg << 23) | comp


def type6(cond, opcode, data, rn, rx):
    dataex = 0xF if data & 0x80 else 0
    return (0b00000010 << 40) | (COND[cond] << 33) | (dataex << 27) | ((opcode >> 2) << 16) | ((data & 0xFF) << 8) \
        | (rn << 4) | rx


def type8(cond, rel, call, addr, delayed):
    return (0b00110 + rel) << 40 | (call << 39) | (COND[cond] << 33) | (delayed << 26) | (addr & M24)


def type9(cond, call, reladdr6, delayed, els, comp):
    return (0b01001 << 40) | (call << 39) | (COND[cond] << 33) | ((reladdr6 & 0x3F) << 27) | (delayed << 26) \
        | (els << 25) | comp


def type11(cond, delayed, els, comp):
    return (0b01010 << 40) | (COND[cond] << 33) | (delayed << 26) | (els << 25) | comp


def type13(term, reladdr):
    return (0b01110 << 40) | (COND[term] << 33) | (reladdr & M24)


DEFAULT = {"op": "nop", "cond": "always", "rn": 0, "rx": 0, "ry": 0, "ra": 0, "rs": 0, "rxa": 0, "rya": 0, "ireg": 0,
           "mreg": 0, "imm": 0, "dag": "none", "cop": "nop", "else": False, "delayed": False, "count": 0}


def ins(**kw):
    w = dict(DEFAULT)
    for k, v in kw.items():
        if k not in w:
            raise ValueError(k)
        w[k] = v
    return w


def prefix(c):
    return "" if c == "always" else f"IF {TEXT[c]} "


def words():
    """-> [(form, text, word48, decode, logical instruction or None)]."""
    out = []
    main = ("always", "eq", "sz", "not_sz")
    add = dict(rn=2, rx=2, ry=3)
    for c in main + ("sv", "not_sv"):
        ok = c in main
        out.append(("type2_alu", f"{prefix(c)}R2 = R2 + R3;", type2(c, ADD_R2), "ok" if ok else "unsupported",
                    ins(op="add_i32", cond=c, **add) if ok else None))
    for c in main:
        out.append(("type2_shifter", f"{prefix(c)}R4 = LSHIFT R1 BY R2;", type2(c, LSHIFT_R4), "ok",
                    ins(op="lshift_r", cond=c, rn=4, rx=1, ry=2)))
        out.append(("type6_shifter", f"{prefix(c)}R4 = LSHIFT R1 BY 3;", type6(c, 0, 3, 4, 1), "ok",
                    ins(op="lshift_i", cond=c, rn=4, rx=1, imm=3)))
        out.append(("type3_store", f"{prefix(c)}DM(I1, M1) = R2;", type3(c, 1, 1, 1, 0, 1, 2), "ok",
                    ins(op="dm_store_post", cond=c, rn=2, ireg=1, mreg=1)))
        out.append(("type3_load", f"{prefix(c)}R2 = DM(I1, M1);", type3(c, 1, 1, 1, 0, 0, 2), "ok",
                    ins(op="dm_load_post", cond=c, rn=2, ireg=1, mreg=1)))
        for op, rel, call, addr in (("jump", 0, 0, 0x9010), ("call", 0, 1, 0x9010), ("jump_pc", 1, 0, 0x10),
                                    ("call_pc", 1, 1, 0xFFFFF0)):
            name = "CALL" if call else "JUMP"
            tgt = f"(PC, {addr - (1 << 24) if addr >> 23 else addr})" if rel else f"0x{addr:06X}"
            for dl in (0, 1):
                out.append((f"type8_{op}", f"{prefix(c)}{name} {tgt}{' (DB)' if dl else ''};",
                            type8(c, rel, call, addr, dl), "ok", ins(op=op, cond=c, imm=addr, delayed=bool(dl))))
        out.append(("type9_jump_pc6", f"{prefix(c)}JUMP (PC, 2);", type9(c, 0, 2, 0, 0, 0), "ok",
                    ins(op="jump_pc6", cond=c, imm=2)))
        out.append(("type9_jump_pc6_cop", f"{prefix(c)}JUMP (PC, 2), R2 = R2 + R3;", type9(c, 0, 2, 0, 0, ADD_R2), "ok",
                    ins(op="jump_pc6", cond=c, imm=2, cop="add_i32", **add)))
        out.append(("type9_call_pc6", f"{prefix(c)}CALL (PC, -2) (DB);", type9(c, 1, -2, 1, 0, 0), "ok",
                    ins(op="call_pc6", cond=c, imm=0x3E, delayed=True)))
        out.append(("type11_rts", f"{prefix(c)}RTS;", type11(c, 0, 0, 0), "ok", ins(op="rts", cond=c)))
        out.append(("type11_rts_db", f"{prefix(c)}RTS (DB);", type11(c, 1, 0, 0), "ok",
                    ins(op="rts", cond=c, delayed=True)))
        if c != "always":
            out.append(("type9_jump_pc6_else", f"{prefix(c)}JUMP (PC, 2), ELSE R2 = R2 + R3;",
                        type9(c, 0, 2, 0, 1, ADD_R2), "ok",
                        ins(op="jump_pc6", cond=c, imm=2, cop="add_i32", **add, **{"else": True})))
            out.append(("type11_rts_else", f"{prefix(c)}RTS, ELSE R2 = R2 + R3;", type11(c, 0, 1, ADD_R2), "ok",
                        ins(op="rts", cond=c, cop="add_i32", **add, **{"else": True})))
            # not lifted (DOMAIN_V13 B1): a condition with a parallel compute on rts / call_pc6 / delayed jump_pc6
            out.append(("type11_rts_cop", f"{prefix(c)}RTS, R2 = R2 + R3;", type11(c, 0, 0, ADD_R2), "unsupported",
                        None))
            out.append(("type9_call_pc6_cop", f"{prefix(c)}CALL (PC, 2), R2 = R2 + R3;", type9(c, 1, 2, 0, 0, ADD_R2),
                        "unsupported", None))
            out.append(("type9_jump_pc6_db_cop", f"{prefix(c)}JUMP (PC, 2) (DB), R2 = R2 + R3;",
                        type9(c, 0, 2, 1, 0, ADD_R2), "unsupported", None))
    for t in ("eq", "ge", "sz", "not_sz", "sv", "always"):
        ok = t in ("eq", "ge")
        text = "FOREVER" if t == "always" else TEXT[t]
        out.append(("type13_do_until", f"DO (PC, 3) UNTIL {text};", type13(t, 3), "ok" if ok else "unsupported",
                    ins(op="do_until", cond=t, imm=3) if ok else None))
    return out


def field(word, hi, lo):
    return (word >> lo) & ((1 << (hi - lo + 1)) - 1)
