"""oracle.v17.words: the "words" array of lab.v17ops.v1 (the oracle's own encoder, oracle/v17_encode.py).

- the array equals v17_encode.words() (hex, decode outcome, logical instruction in the program-word encoding);
- every word is re-read here with the field positions typed again from the TR opcode figures: Type 14 (p. A-63:
  47:45 000, 44:42 100, G 41, D 40, UREG 39:32, ADDR 31:0) and Type 18 (p. A-72: 47:45 000, 44:40 10100, BOP 39:37,
  bit 36 blank, SREG 35:32, DATA 31:0); the fields agree with the text and with the logical instruction;
- the expected decode outcome follows DOMAIN_V17 section 1 (and DOMAIN_V11 for the store): Type 14 with G = DM and
  UREG 0x7B is mode1_load_abs (D = read) or mode1_store_abs (D = write); Type 18 with BOP Set / Clear (TR p. A-19)
  and SREG MODE1 is bit_set_mode1 / bit_clr_mode1 for every mask (the mask is checked when the word executes);
  everything else here is unsupported;
- the encoder reproduces the asm21k word 117b0000c106 (DM(0xC106) = MODE1, STATUS.md g21k f179cf8, OBS);
- the two words the coordinator asked for: MODE1 = DM(0xC000) and BIT SET / CLR MODE1 0x00010000;
- every word is distinct.
"""
import re
import unittest

from common_v17 import data_v17
import generate_v13 as g13
import v17_encode as enc


def f(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


SYS = {"USTAT1": 0b0000, "USTAT2": 0b0001, "IRPTL": 0b1001, "MODE2": 0b1010, "MODE1": 0b1011, "ASTAT": 0b1100,
       "IMASK": 0b1101, "STKY": 0b1110, "IMASKP": 0b1111}     # TR Table A-9 (p. A-26), column 0111, typed again
BOPS = {"SET": 0b000, "CLR": 0b001, "TGL": 0b010, "TST": 0b100, "XOR": 0b101}   # TR p. A-19, typed again


class WordsV17(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.words = data_v17()["words"]

    def test_equals_encoder(self):
        mine = [{"form": a, "text": b, "word": f"{c:012x}", "decode": d, "ins": None if e is None else g13.enc_word(e)}
                for a, b, c, d, e in enc.words()]
        self.assertEqual(self.words, mine)

    def test_requested_words(self):
        by_text = {w["text"]: w["word"] for w in self.words}
        self.assertEqual(by_text["MODE1 = DM(0x0000C000);"], "107b0000c000")
        self.assertEqual(by_text["BIT SET MODE1 0x00010000;"], "140b00010000")
        self.assertEqual(by_text["BIT CLR MODE1 0x00010000;"], "142b00010000")
        self.assertEqual(by_text["DM(0x0000C106) = MODE1;"], "117b0000c106")       # asm21k, OBS

    def test_fields(self):
        for w in self.words:
            x = int(w["word"], 16)
            self.assertLess(x, 1 << 48)
            self.assertEqual(f(x, 47, 45), 0, w)
            ins = w["ins"]
            if w["form"].startswith("type14"):
                self.assertEqual(f(x, 44, 42), 0b100, w)
                g, d, ureg, addr = f(x, 41, 41), f(x, 40, 40), f(x, 39, 32), f(x, 31, 0)
                m = re.fullmatch(r"(?:(\w+) = (DM|PM)\(0x([0-9A-F]+)\)|(DM|PM)\(0x([0-9A-F]+)\) = (\w+));", w["text"])
                self.assertIsNotNone(m, w)
                if m.group(1):
                    reg, mem, a, dd = m.group(1), m.group(2), int(m.group(3), 16), 0
                else:
                    reg, mem, a, dd = m.group(6), m.group(4), int(m.group(5), 16), 1
                self.assertEqual((g, d, ureg, addr), (int(mem == "PM"), dd, 0x70 | SYS[reg], a), w)
                ok = g == 0 and ureg == 0x7B
                self.assertEqual(w["decode"], "ok" if ok else "unsupported", w)
                if ok:
                    self.assertEqual(ins["op"], "mode1_store_abs" if d else "mode1_load_abs", w)
                    self.assertEqual(int(ins["imm"], 16), addr, w)
            else:
                self.assertEqual(f(x, 44, 40), 0b10100, w)
                self.assertEqual(f(x, 36, 36), 0, w)                  # blank in the figure
                bop, sreg, data = f(x, 39, 37), f(x, 35, 32), f(x, 31, 0)
                m = re.fullmatch(r"BIT (\w+) (\w+) 0x([0-9A-F]{8});", w["text"])
                if m:
                    self.assertEqual((bop, sreg, data), (BOPS[m.group(1)], SYS[m.group(2)], int(m.group(3), 16)), w)
                else:
                    self.assertNotIn(bop, BOPS.values(), w)
                ok = bop in (0b000, 0b001) and sreg == SYS["MODE1"]
                self.assertEqual(w["decode"], "ok" if ok else "unsupported", w)
                if ok:
                    self.assertEqual(ins["op"], "bit_set_mode1" if bop == 0 else "bit_clr_mode1", w)
                    self.assertEqual(int(ins["imm"], 16), data, w)
            if ins is not None:
                self.assertEqual((ins["cond"], ins["cop"], ins["delayed"], ins["count"]),
                                 ("always", "nop", False, "00000000"), w)
                others = {k: v for k, v in ins.items() if k not in ("op", "imm", "cond", "cop", "delayed", "count",
                                                                    "dag", "else")}
                self.assertTrue(all(v == 0 for v in others.values()), w)

    def test_distinct_and_complete(self):
        self.assertEqual(len({w["word"] for w in self.words}), len(self.words))
        ops = {w["ins"]["op"] for w in self.words if w["ins"]}
        self.assertEqual(ops, {"mode1_load_abs", "mode1_store_abs", "bit_set_mode1", "bit_clr_mode1"})
        self.assertEqual({w["text"].split()[1] for w in self.words if w["form"].startswith("type18_")
                          and w["text"].startswith("BIT")}, set(BOPS))


if __name__ == "__main__":
    unittest.main()
