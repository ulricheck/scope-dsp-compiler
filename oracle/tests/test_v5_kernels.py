"""oracle.v5.kernels: kernels mode (lab.v5kernels.v1) against the second
method (the V5-KERNELS.md listings parsed, with `JUMP (PC, lbl)` encoded
and decoded as a 24-bit RELADDR, and interpreted instruction by
instruction), fixed rows, jump facts, and coverage."""
import unittest
from collections import Counter

from common_v5 import rows_v5
import v3_second as s2
import v5_second as s5
import generate_v5 as g5

SLOTS = {"clip_hi_pc": ("x", "lim"), "repeat_gain_pc": ("x", "g", "n"), "mf_overlap": ("a", "b", "x", "y")}
OUTS = {"clip_hi_pc": ("out",), "repeat_gain_pc": ("out",), "mf_overlap": ("s1", "d")}


def second(r):
    ins = {k: int(v, 16) for k, v in r["inputs"].items()}
    try:
        return s5.run_kernel(r["kernel"], ins)
    except s2.Reject as e:
        return e


def rej(fn, *a):
    try:
        fn(*a)
        return False
    except s2.Reject:
        return True


class KernelsV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v5(21065, 1024, "kernels")
        cls.rows_b = rows_v5(3, 512, "kernels")
        cls.res = [second(r) for r in cls.rows]

    def check(self, rows, res):
        for r, got in zip(rows, res):
            self.assertEqual(tuple(r["inputs"]), SLOTS[r["kernel"]], r)
            if isinstance(got, s2.Reject):
                self.assertEqual(got.error, "unsupported_number", r)
                for k in ("out", "state", "steps", "status_out_00000", "status_out_7ffff"):
                    self.assertIsNone(r[k], r)
                self.assertEqual(r["error"], "unsupported_number", r)
                continue
            self.assertEqual(got["result"], "ok", r)
            self.assertNotIn("error", r, r)
            self.assertEqual(tuple(r["out"]), OUTS[r["kernel"]], r)
            self.assertEqual(r["out"], {k: f"{v:08x}" for k, v in got["out"].items()}, r)
            self.assertEqual(r["state"], {}, r)
            self.assertIs(type(r["steps"]), int)
            self.assertEqual(r["steps"], got["steps"], r)
            self.assertEqual(r["status_out_00000"], f"{got['st0']:05x}", r)
            self.assertEqual(r["status_out_7ffff"], f"{got['st1']:05x}", r)

    def test_second_method_agrees(self):
        self.check(self.rows, self.res)
        self.check(self.rows_b, [second(r) for r in self.rows_b])

    def test_fixed_rows_hand_values(self):
        for name, inputs, expect, steps, sts, note in g5.FIXED_KERNELS:
            got = second({"kernel": name, "inputs": inputs})
            if isinstance(expect, str):
                self.assertIsInstance(got, s2.Reject, note)
                continue
            self.assertEqual({k: f"{v:08x}" for k, v in got["out"].items()}, expect, note)
            if steps is not None:
                self.assertEqual(got["steps"], steps, note)
            if sts is not None:
                self.assertEqual((f"{got['st0']:05x}", f"{got['st1']:05x}"), sts, note)

    def test_listing_facts(self):
        ks = s5.kernels()
        # RELADDR fields as the assembler reading gives them (label - own address).
        fields = {}
        for name, (_, prog, labels) in ks.items():
            for idx, ins in enumerate(prog):
                if ins[0] == "jump_pc":
                    lbl = s5.RET_SYNC if ins[2] == "ret_sync" else s5.ENTRY + labels[ins[2]]
                    fields[name, idx] = f"{s5.encode_rel(lbl - (s5.ENTRY + idx)):06x}"
        self.assertEqual(fields, {("clip_hi_pc", 3): "000002", ("clip_hi_pc", 6): "fff18c",
                                  ("repeat_gain_pc", 5): "ffffff", ("repeat_gain_pc", 8): "fff18a",
                                  ("mf_overlap", 6): "fff18c"})
        keep = s5.run_kernel("clip_hi_pc", {"x": 0x3F800000, "lim": 0x40000000})
        self.assertNotIn(4, keep["trace"])           # PASS suppressed
        self.assertEqual(keep["steps"], 8)
        loop = s5.run_kernel("repeat_gain_pc", {"x": 0x3F800000, "g": 0x3F800000, "n": 0})
        self.assertEqual((loop["result"], loop["steps"]), ("step_limit", 128))
        ov = s5.run_kernel("mf_overlap", {"a": 0x3F800000, "b": 0x40000000, "x": 0x3F800000, "y": 0x40000000})
        # F8 <- component 1 (ALU sum); F9 <- component 2 (ALU difference); F10 <- component 1.
        self.assertEqual(ov["written_by"], (((8, 1),), ((9, 2), (10, 1))))

    def test_reference_point_matters(self):
        """With target = P + 1 + rel (next-instruction reading) the listings
        no longer reproduce the rows, so the rows pin the DOMAIN_V5 reading."""
        class Off(s5.Machine):
            def step(self):
                ins = self.prog[self.pc - s5.ENTRY] if 0 <= self.pc - s5.ENTRY < len(self.prog) else None
                if ins and ins[0] == "jump_pc" and not self.pending and self.cond(ins[1]):
                    self.trace.append(self.pc - s5.ENTRY)
                    lbl = s5.RET_SYNC if ins[2] == "ret_sync" else s5.ENTRY + self.labels[ins[2]]
                    target = self.pc + 1 + (lbl - self.pc)
                    self.steps += 1
                    if ins[3]:
                        self.pending, self.target, self.pc = 2, target, self.pc + 1
                    else:
                        self.pc = target
                    return None
                return super().step()
        slots, prog, labels = s5.kernels()["clip_hi_pc"]
        mem = {0xC100: 0x3F800000, 0xC300: 0x40000000}
        m = Off(prog, labels, mem, 0, set())
        with self.assertRaisesRegex(ValueError, "outside the kernel"):
            m.run()                                  # skips the store, lands at 0x8193

    def test_range_check(self):
        prog = [("jump_pc", None, "far", False)]
        m = s5.Machine(prog, {"far": -0x9001}, {}, 0, set())   # target -1
        self.assertEqual(m.step(), "unsupported_state")
        self.assertEqual((m.pc, m.steps), (s5.ENTRY, 0))
        m = s5.Machine([("jump_pc", "EQ", "far", False)], {"far": -0x9001}, {}, 0, set())
        self.assertIsNone(m.step())                  # false condition: no range check
        self.assertEqual(m.pc, s5.ENTRY + 1)
        self.assertEqual(s5.decode_rel(s5.encode_rel(-1)), -1)
        with self.assertRaises(ValueError):
            s5.parse_instr("F8 = F0 * F4, F8 = F8 + F12, F8 = F8 - F12")
        with self.assertRaises(ValueError):
            s5.parse_instr("F2 = F8 + F12, F2 = F8 - F12")

    def test_coverage(self):
        c = Counter()
        for r, got in zip(self.rows, self.res):
            k = r["kernel"]
            ins = {s: int(v, 16) for s, v in r["inputs"].items()}
            if isinstance(got, s2.Reject):
                c[k, "rej"] += 1
                if k == "mf_overlap" and rej(s2.mul_f32, ins["a"], ins["b"]):
                    try:                              # ALU chain all in domain?
                        s1 = s2.add_f32(ins["x"], ins["y"])
                        s2.add_f32(s1, ins["y"])
                        s2.sub_f32(s1, ins["y"])
                        c[k, "rej_product_only"] += 1
                    except s2.Reject:
                        pass
                continue
            c[k, "ok"] += 1
            if k == "clip_hi_pc":
                c[k, "steps", got["steps"]] += 1
            if k == "repeat_gain_pc":
                c[k, "n", ins["n"]] += 1
            if k == "mf_overlap":
                s1 = s2.add_f32(ins["x"], ins["y"])
                t, d = s2.add_f32(s1, ins["y"]), s2.sub_f32(s1, ins["y"])
                if t >> 31 != d >> 31:
                    c[k, "anor", "t_neg" if t >> 31 else "d_neg"] += 1
                p = s2.mul_f32(ins["a"], ins["b"])
                c[k, "p", "zero" if p == 0 else "neg" if p >> 31 else "pos"] += 1
                if d != ins["x"]:
                    c[k, "d_ne_x"] += 1
                self.assertEqual(got["steps"], 9)
        for k in SLOTS:
            self.assertGreaterEqual(c[k, "ok"], 64, k)
            self.assertGreaterEqual(c[k, "rej"], 8, k)
        for s in (8, 9):
            self.assertGreaterEqual(c["clip_hi_pc", "steps", s], 16, s)
        for n in range(1, 9):
            self.assertGreaterEqual(c["repeat_gain_pc", "n", n], 4, n)
        self.assertGreaterEqual(c["mf_overlap", "rej_product_only"], 16)
        for side in ("t_neg", "d_neg"):
            self.assertGreaterEqual(c["mf_overlap", "anor", side], 8, side)
        for kind in ("zero", "neg", "pos"):
            self.assertGreaterEqual(c["mf_overlap", "p", kind], 8, kind)
        self.assertGreaterEqual(c["mf_overlap", "d_ne_x"], 4)
        self.__class__.counts = c


if __name__ == "__main__":
    unittest.main()
