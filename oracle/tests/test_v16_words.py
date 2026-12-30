"""oracle.v16.words: the "words" array of lab.v16ops.v1 (the oracle's own encoder, oracle/v16_encode.py).

- the array equals v16_encode.words() (hex, decode outcome, logical instruction in the program-word encoding);
- every word is re-read here with field positions typed again from TR Appendix A (Types 2, 3, 6, 8, 9, 11, 13):
  the type bits, COND / TERM = the UM Table 3-4 code of the instruction's condition (SZ 8, NOT SZ 24), J, E, B,
  RELADDR / ADDR, U / D / G / UREG / I / M and the compute field (RN, RX, RY, CU, OPCODE) agree with the
  logical instruction; blank fields are zero;
- the expected decode outcome follows DOMAIN_V16 section 2: TRUE, EQ, SZ, NOT SZ accepted in every condition field;
  SV / NOT SV not; TERM SZ / NOT SZ / FOREVER / SV unsupported, TERM EQ / GE accepted; a condition with a parallel
  compute only on a nondelayed jump_pc6 (B1);
- the encoder reproduces the contract's asm21k Type 6 example (DOMAIN_V10: ASHIFT BY -3 = 023e7801fd01);
- each form has IF SZ and IF NOT SZ words, every word is distinct.
"""
import collections
import unittest

from common_v16 import data_v16
import generate_v13 as g13
import v16_encode as enc

CODE = {"eq": 0, "lt": 1, "le": 2, "sv": 7, "sz": 8, "ne": 16, "ge": 17, "gt": 18, "not_sv": 23, "not_sz": 24,
        "always": 31}                                 # UM Table 3-4, typed again
TYPE = {"type2": (0b000, 0b00001), "type3": (0b010, None), "type6": (0b000, 0b00010), "type8_jump": (0, 0b00110),
        "type8_call": (0, 0b00110), "type8_jump_pc": (0, 0b00111), "type8_call_pc": (0, 0b00111),
        "type9": (0, 0b01001), "type11": (0, 0b01010), "type13": (0, 0b01110)}


def f(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def comp_of(ins):
    """(cu, opcode, rn, rx, ry) of the compute in ins (add_i32: ALU 0x01; lshift_r: shifter 0x00)."""
    op = ins["cop"] if ins["cop"] != "nop" else ins["op"]
    if op == "add_i32":
        return (0, 0x01, ins["rn"], ins["rx"], ins["ry"])
    if op == "lshift_r":
        return (2, 0x00, ins["rn"], ins["rx"], ins["ry"])
    return None


class WordsV16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.words = data_v16()["words"]

    def test_equals_encoder(self):
        mine = [{"form": a, "text": b, "word": f"{c:012x}", "decode": d, "ins": None if e is None else g13.enc_word(e)}
                for a, b, c, d, e in enc.words()]
        self.assertEqual(self.words, mine)

    def test_type6_example(self):
        self.assertEqual(f"{enc.type6('always', 0b00000100, 0xFD, 0, 1):012x}", "023e7801fd01")

    def test_distinct_and_both_conditions(self):
        self.assertEqual(len({w["word"] for w in self.words}), len(self.words))
        conds = collections.defaultdict(set)
        for w in self.words:
            c = next(k for k, v in CODE.items() if v == f(int(w["word"], 16), 37, 33))
            conds[w["form"]].add(c)
        for form, cs in conds.items():
            self.assertTrue({"sz", "not_sz"} <= cs, form)

    def test_fields(self):
        for w in self.words:
            word, form, ins = int(w["word"], 16), w["form"], w["ins"]
            self.assertLess(word, 1 << 48)
            cond = f(word, 37, 33)
            text = w["text"]
            if " SZ" in text and "NOT SZ" not in text:
                self.assertEqual(cond, 8, text)
            if "NOT SZ" in text:
                self.assertEqual(cond, 24, text)
            if not text.startswith(("IF", "DO")):
                self.assertEqual(cond, 31, text)
            if ins is None:
                continue
            self.assertEqual(CODE[ins["cond"]], cond, text)
            imm = int(ins["imm"], 16)
            if form.startswith("type2"):
                self.assertEqual((f(word, 47, 45), f(word, 44, 40), f(word, 39, 38), f(word, 32, 23), f(word, 22, 22)),
                                 (0, 1, 0, 0, 0), text)
                self.assertEqual((f(word, 21, 20), f(word, 19, 12), f(word, 11, 8), f(word, 7, 4), f(word, 3, 0)),
                                 comp_of(ins), text)
            elif form.startswith("type3"):
                self.assertEqual((f(word, 47, 45), f(word, 44, 44), f(word, 43, 41), f(word, 40, 38), f(word, 32, 32)),
                                 (0b010, 1, ins["ireg"], ins["mreg"], 0), text)
                self.assertEqual((f(word, 31, 31), f(word, 30, 23), f(word, 22, 0)),
                                 (int(ins["op"] == "dm_store_post"), ins["rn"], 0), text)
            elif form.startswith("type6"):
                self.assertEqual((f(word, 47, 40), f(word, 30, 27), f(word, 21, 16), f(word, 15, 8), f(word, 7, 4),
                                  f(word, 3, 0)), (0b00000010, 0, 0, imm, ins["rn"], ins["rx"]), text)
            elif form.startswith("type8"):
                rel = ins["op"].endswith("_pc")
                self.assertEqual((f(word, 47, 45), f(word, 44, 40), f(word, 39, 39), f(word, 38, 38), f(word, 32, 27),
                                  f(word, 26, 26), f(word, 25, 25), f(word, 24, 24), f(word, 23, 0)),
                                 (0, 0b00111 if rel else 0b00110, int(ins["op"].startswith("call")), 0, 0,
                                  int(ins["delayed"]), 0, 0, imm), text)
            elif form.startswith("type9"):
                self.assertEqual((f(word, 44, 40), f(word, 39, 39), f(word, 38, 38), f(word, 32, 27), f(word, 26, 26),
                                  f(word, 25, 25), f(word, 24, 24), f(word, 23, 23)),
                                 (0b01001, int(ins["op"] == "call_pc6"), 0, imm, int(ins["delayed"]), int(ins["else"]),
                                  0, 0), text)
                cp = comp_of(ins) if ins["cop"] != "nop" else None
                if cp is None:
                    self.assertEqual(f(word, 22, 0), 0, text)
                else:
                    self.assertEqual((f(word, 21, 20), f(word, 19, 12), f(word, 11, 8), f(word, 7, 4), f(word, 3, 0)),
                                     cp, text)
            elif form.startswith("type11"):
                self.assertEqual((f(word, 44, 40), f(word, 39, 38), f(word, 32, 27), f(word, 26, 26), f(word, 25, 25),
                                  f(word, 24, 24)), (0b01010, 0, 0, int(ins["delayed"]), int(ins["else"]), 0), text)
                if ins["cop"] == "nop":
                    self.assertEqual(f(word, 22, 0), 0, text)
            elif form.startswith("type13"):
                self.assertEqual((f(word, 44, 40), f(word, 23, 0), f(word, 32, 24)), (0b01110, imm, 0), text)
            else:
                self.fail(form)

    def test_expected_decode(self):
        for w in self.words:
            word, form = int(w["word"], 16), w["form"]
            c = f(word, 37, 33)
            if form == "type13_do_until":
                want = c in (0, 1, 2, 16, 17, 18)
            else:
                want = c in (0, 1, 2, 16, 17, 18, 8, 24, 31)
                cop = f(word, 22, 0) != 0 and form.startswith(("type9", "type11")) and not f(word, 25, 25)
                if cop and c != 31:
                    want = want and form.startswith("type9") and not f(word, 39, 39) and not f(word, 26, 26)
            self.assertEqual(w["decode"], "ok" if want else "unsupported", w["text"])
            self.assertEqual(w["ins"] is None, not want, w["text"])


if __name__ == "__main__":
    unittest.main()
