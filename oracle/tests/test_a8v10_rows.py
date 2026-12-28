"""oracle.a8v10.rows: lab.a8v10.v1 schema and coverage: >= 150 rows per
kernel, slots as in the .abi manifests, xorshift chains carry the state,
every bitcrush count 0..31 and the 24 stated out-of-domain counts, every
rotate class k mod 32 as a small, a >= 32, a negative and a huge k, field
sign edges, I7 0/1, rejections only for bitcrush (unsupported_number, pc
`any`), and hand-checked rows."""
import re
import unittest
from collections import Counter, defaultdict

from common_a8v10 import KERNELS, KEYS, committed
import a8v10_second as s2

HEX8 = re.compile(r"^[0-9a-f]{8}$")
S_OOD = [v & 0xFFFFFFFF for v in (32, 33, 63, 64, 100, 127, 128, 255, 256, 0x1000, -1, -2, -16, -31, -32, -33,
                                  -127, -128, -129, -(1 << 31), (1 << 31) - 1, 0x80000005, 0xFFFFFF00, 0x120)]


def s32(h):
    v = int(h, 16)
    return v - (1 << 32) if v >> 31 else v


class RowsA8V10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = committed()
        cls.by = defaultdict(list)
        for r in cls.rows:
            cls.by[r["kernel"]].append(r)
        cls.t = {(r["kernel"], r["tag"]): r for r in cls.rows if r["tag"].startswith("edge:")}

    def test_schema_and_slots(self):
        self.assertEqual(set(self.by), set(KERNELS))
        for r in self.rows:
            self.assertEqual(list(r), KEYS)
            slots = s2.abi_slots(r["kernel"])
            self.assertEqual(list(r["inputs"]), [s["name"] for s in slots if s["kind"] != "sync_out"])
            for v in r["inputs"].values():
                self.assertRegex(v, HEX8)
            self.assertIn(r["i7"], (0, 1))
            if r["outcome"] == "ok":
                self.assertEqual((r["error"], r["reject_pc"]), (None, None))
                self.assertEqual(list(r["out"]), [s["name"] for s in slots if s["kind"] == "sync_out"])
                self.assertEqual(list(r["state"]), [s["name"] for s in slots if s["kind"] == "state"])
                for v in list(r["out"].values()) + list(r["state"].values()):
                    self.assertRegex(v, HEX8)
            else:
                self.assertEqual(r["outcome"], "rejected")
                self.assertEqual(r["error"], "unsupported_number")
                self.assertEqual((r["reject_pc"], r["out"], r["state"]), ("any", None, None))

    def test_counts(self):
        for k, rs in self.by.items():
            self.assertGreaterEqual(len(rs), 150, k)
            self.assertEqual({r["i7"] for r in rs}, {0, 1}, k)
            c = Counter(r["error"] for r in rs)
            if k == "bitcrush":
                self.assertGreater(c["unsupported_number"], 40)
                self.assertGreater(c[None], 300)
            else:
                self.assertEqual(set(c), {None}, k)                # every input in domain

    def test_chains_carry_state(self):
        chains = defaultdict(list)
        for r in self.rows:
            chains[r["chain"]].append(r)
        longest = Counter()
        for cid, rs in chains.items():
            self.assertEqual([r["seq"] for r in rs], list(range(len(rs))), cid)
            self.assertEqual(len({r["kernel"] for r in rs}), 1)
            for a, b in zip(rs, rs[1:]):
                self.assertEqual(a["outcome"], "ok")
                self.assertEqual(b["inputs"]["state"], a["state"]["state"], cid)
                self.assertEqual(a["out"]["raw"], a["state"]["state"], cid)
                self.assertNotEqual(a["i7"], b["i7"])
            longest[rs[0]["kernel"]] = max(longest[rs[0]["kernel"]], len(rs))
        self.assertGreaterEqual(longest["xorshift"], 40)
        for k in ("bitcrush", "field12", "flagrot"):
            self.assertEqual(longest[k], 1, k)                     # no state slot: single samples
        self.assertGreaterEqual(sum(len(rs) > 1 for rs in chains.values()), 10)

    def test_xorshift(self):
        # Marsaglia's xorshift32 13/17/5 from 1: 270369, 67634689 (well-known first values)
        c = [r for r in self.rows if r["chain"] == self.t["xorshift", "edge:chain_from_1"]["chain"]]
        self.assertEqual([r["out"]["raw"] for r in c[:2]], ["00042021", "04080601"])
        self.assertEqual(c[0]["out"]["noisef"], "39040420")       # 270369 * 2^-31 exact
        for r in self.rows:
            if r["kernel"] == "xorshift" and r["inputs"]["state"] == "00000000":
                self.assertEqual(r["state"]["state"], "00000000")  # 0 is a fixed point
        r = self.t["xorshift", "edge:to_80000000"]
        self.assertEqual((r["out"]["raw"], r["out"]["noise24"], r["out"]["noisef"]),
                         ("80000000", "ff800000", "bf800000"))
        r = self.t["xorshift", "edge:to_7fffffff"]
        self.assertEqual((r["out"]["noise24"], r["out"]["noisef"]), ("007fffff", "3f7fffff"))  # truncated, not 1.0
        r = self.t["xorshift", "edge:to_01000001"]
        self.assertEqual(r["out"]["noisef"], "3c000000")          # 2^-7 + 2^-31: low bit dropped

    def test_bitcrush_counts(self):
        ok, bad = Counter(), set()
        for r in self.by["bitcrush"]:
            s = s32(r["inputs"]["drop"])
            self.assertEqual(r["outcome"] == "ok", 0 <= s <= 31, r["tag"])
            if r["outcome"] == "ok":
                ok[s] += 1
            else:
                bad.add(int(r["inputs"]["drop"], 16))
        self.assertEqual(set(ok), set(range(32)))
        self.assertGreaterEqual(min(ok.values()), 8)
        self.assertTrue(set(S_OOD) <= bad)
        self.assertEqual(self.t["bitcrush", "edge:s_ood_32_x0"]["error"], "unsupported_number")
        self.assertEqual(self.t["bitcrush", "edge:s_ood_-1_x0"]["error"], "unsupported_number")
        r = self.t["bitcrush", "edge:s0_x7fffffff"]
        self.assertEqual((r["out"]["q"], r["out"]["g"], r["out"]["qf"]), ("7fffffff", "0fffffff", "3f7fffff"))
        r = self.t["bitcrush", "edge:s31_x80000000"]
        self.assertEqual(r["out"], {"q": "80000000", "a": "ffffffff", "u": "00000001", "h": "00000000",
                                    "g": "f0000000", "qf": "bf800000"})
        r = self.t["bitcrush", "edge:s31_all_ones"]
        self.assertEqual(r["out"], {"q": "80000000", "a": "ffffffff", "u": "00000001", "h": "80000000",
                                    "g": "ffffffff", "qf": "bf800000"})
        r = self.t["bitcrush", "edge:s4_xffffffff"]
        self.assertEqual(r["out"], {"q": "fffffff0", "a": "ffffffff", "u": "0fffffff", "h": "fffffff0",
                                    "g": "ffffffff", "qf": "b2000000"})   # -16 * 2^-31 = -2^-27 (biased exponent 100)

    def test_flagrot_classes(self):
        seen = defaultdict(set)
        for r in self.by["flagrot"]:
            k = int(r["inputs"]["k"], 16)
            sk = s32(r["inputs"]["k"])
            kind = "small" if k < 32 else "neg" if sk < 0 else "big"
            seen[kind].add(k % 32)
            x, n = int(r["inputs"]["in"], 16), k % 32
            rl = ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF
            self.assertEqual(r["out"]["rl"], f"{rl:08x}")
        for kind in ("small", "neg", "big"):
            self.assertEqual(seen[kind], set(range(32)), kind)
        r = [r for r in self.by["flagrot"] if r["inputs"] == {"in": "80000001", "k": "00000001"}]
        if r:
            self.assertEqual((r[0]["out"]["rl"], r[0]["out"]["rr"]), ("00000003", "c0000000"))
        r = self.t["flagrot", "edge:flags_00000000"]
        self.assertEqual(r["out"], {"set": "00000008", "clr": "00000000", "tgl": "80000000", "r7": "00000000",
                                    "rl": "00000000", "rr": "00000000", "mix": "80000000"})
        r = self.t["flagrot", "edge:flags_ffffffff"]
        self.assertEqual(r["out"], {"set": "ffffffff", "clr": "fffdffff", "tgl": "7fffffff", "r7": "ffffffff",
                                    "rl": "ffffffff", "rr": "ffffffff", "mix": "7fffffff"})
        r = self.t["flagrot", "edge:k_neg_ffffffe1"]                # k = -31: rotate left by 1
        x = int(r["inputs"]["in"], 16)
        self.assertEqual(r["out"]["rl"], f"{((x << 1) | (x >> 31)) & 0xFFFFFFFF:08x}")

    def test_field12_edges(self):
        t = self.t
        self.assertEqual(t["field12", "edge:w00800000"]["out"]["sb"], "fffff800")
        self.assertEqual(t["field12", "edge:w007ff000"]["out"]["sb"], "000007ff")
        self.assertEqual(t["field12", "edge:w00fff000"]["out"]["sb"], "ffffffff")
        self.assertEqual(t["field12", "edge:w00080000"]["out"]["s16"], "ffff8000")
        self.assertEqual(t["field12", "edge:w0007fff0"]["out"]["s16"], "00007fff")
        self.assertEqual(t["field12", "edge:w00000080"]["out"]["s8"], "ffffff80")
        self.assertEqual(t["field12", "edge:w0000007f"]["out"]["s8"], "0000007f")
        self.assertEqual(t["field12", "edge:w0000fff0"]["out"]["ua"], "00000fff")
        self.assertEqual(t["field12", "edge:all_zero"]["out"], {"ua": "00000000", "sb": "00000000", "s16": "00000000",
                                                              "s8": "00000000", "packed": "00000004",
                                                              "pk2": "00000000"})
        self.assertEqual(t["field12", "edge:all_ones"]["out"], {"ua": "00000fff", "sb": "ffffffff", "s16": "ffffffff",
                                                              "s8": "ffffffff", "packed": "ffffff04",
                                                              "pk2": "ffffffff"})
        r = t["field12", "edge:field_max"]                         # b = 0x1fff masked to 0xfff; a = 0xfff on top
        self.assertEqual((r["out"]["packed"], r["out"]["pk2"]), ("ffffff04", "fffff000"))


if __name__ == "__main__":
    unittest.main()
