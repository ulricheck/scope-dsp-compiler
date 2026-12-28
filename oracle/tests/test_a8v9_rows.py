"""oracle.a8v9.rows: lab.a8v9.v1 schema and coverage: >= 150 rows per kernel,
slots as in the .abi manifests, chained samples carry the state, every pointer
position, wrap edges both ways, I7 0/1, rejections with the DOMAIN_V9 class
(pc `any`), and a few hand-checked edge rows."""
import re
import unittest
from collections import Counter, defaultdict

from common_a8v9 import CIRC, KEYS, committed
import a8v9_second as s2

HEX8 = re.compile(r"^[0-9a-f]{8}$")
F1, F2 = "3f800000", "40000000"


def s32(h):
    v = int(h, 16)
    return v - (1 << 32) if v >> 31 else v


class RowsA8V9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = committed()
        cls.by = defaultdict(list)
        for r in cls.rows:
            cls.by[r["kernel"]].append(r)

    def test_schema_and_slots(self):
        self.assertEqual(set(self.by), {"delayv", "fir8", "comb", "blockgain"})
        for r in self.rows:
            self.assertEqual(list(r), KEYS)
            slots = s2.abi_slots(r["kernel"])
            ins = [s for s in slots if s["kind"] != "sync_out"]
            self.assertEqual(list(r["inputs"]), [s["name"] for s in ins])
            for s in ins:
                v = r["inputs"][s["name"]]
                if s["kind"] == "circ":
                    self.assertEqual(list(v), ["ptr", "buf"])
                    self.assertEqual(len(v["buf"]), s["n"])
                    for x in [v["ptr"]] + v["buf"]:
                        self.assertRegex(x, HEX8)
                elif s["kind"].endswith("array"):
                    self.assertEqual(len(v), s["n"])
                    for x in v:
                        self.assertRegex(x, HEX8)
                else:
                    self.assertRegex(v, HEX8)
            self.assertIn(r["i7"], (0, 1))
            if r["outcome"] == "ok":
                self.assertEqual((r["error"], r["reject_pc"]), (None, None))
                self.assertEqual(list(r["out"]), [s["name"] for s in slots if s["kind"] == "sync_out"])
                self.assertEqual(list(r["state"]), [s["name"] for s in slots if s["kind"] in ("circ", "state_array")])
            else:
                self.assertEqual(r["outcome"], "rejected")
                self.assertIn(r["error"], ("unsupported_state", "unsupported_number"))
                self.assertEqual((r["reject_pc"], r["out"], r["state"]), ("any", None, None))

    def test_counts(self):
        for k, rs in self.by.items():
            self.assertGreaterEqual(len(rs), 150, k)
            self.assertEqual({r["i7"] for r in rs}, {0, 1}, k)
            c = Counter(r["error"] for r in rs)
            self.assertGreater(c[None], 140, k)
            self.assertGreater(c["unsupported_number"], 2, k)
            if k in CIRC:
                self.assertGreater(c["unsupported_state"], 5, k)
            else:
                self.assertEqual(c["unsupported_state"], 0, k)   # no circular buffer, L = 0 streams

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
                for k, v in a["state"].items():
                    self.assertEqual(b["inputs"][k], v, (cid, k))
                self.assertNotEqual(a["i7"], b["i7"])             # double buffer alternates
            longest[rs[0]["kernel"]] = max(longest[rs[0]["kernel"]], len(rs))
        for k, (_, _, ln) in CIRC.items():
            self.assertGreater(longest[k], ln, k)                # at least one full walk around the buffer
        self.assertGreaterEqual(longest["blockgain"], 4)

    def test_pointer_positions_and_wraps(self):
        for k, (slot, b, ln) in CIRC.items():
            pos, wraps = set(), set()
            for r in self.by[k]:
                p = int(r["inputs"][slot]["ptr"], 16)
                if r["outcome"] == "rejected":
                    continue
                self.assertTrue(b <= p < b + ln)
                pos.add(p - b)
                q = int(r["state"][slot]["ptr"], 16)
                self.assertTrue(b <= q < b + ln)
                if k == "delayv":
                    d, st = s32(r["inputs"]["d"]), s32(r["inputs"]["step"])
                    wraps.update({"d_up"} if p + d >= b + ln else {"d_down"} if p + d < b else set())
                    wraps.update({"s_up"} if p + st >= b + ln else {"s_down"} if p + st < b else set())
                    self.assertEqual(q, b + (p + st - b) % ln)
                elif k == "fir8":
                    self.assertEqual(q, b + (p + 1 - b) % ln)
                    wraps.update({"end"} if p == b + ln - 1 else set())
                else:
                    self.assertEqual(q, b + (p - 1 - b) % ln)
                    wraps.update({"back"} if p == b else {"tap"} if p + 5 >= b + ln else set())
            self.assertEqual(pos, set(range(ln)), k)
            self.assertEqual(wraps, {"delayv": {"d_up", "d_down", "s_up", "s_down"}, "fir8": {"end"},
                                     "comb": {"back", "tap"}}[k], k)

    def test_rejections(self):
        for k, (slot, b, ln) in CIRC.items():
            badp = [r for r in self.by[k] if not b <= int(r["inputs"][slot]["ptr"], 16) < b + ln]
            self.assertGreater(len(badp), 5, k)
            for r in badp:
                self.assertEqual(r["error"], "unsupported_state", r["tag"])
        for r in self.by["delayv"]:
            p = int(r["inputs"]["buf"]["ptr"], 16)
            if 0xC240 <= p < 0xC250 and (abs(s32(r["inputs"]["d"])) >= 16 or abs(s32(r["inputs"]["step"])) >= 16):
                self.assertEqual(r["error"], "unsupported_state", r["tag"])
        tags = {r["tag"] for r in self.by["delayv"] if r["error"] == "unsupported_state"}
        for t in ("edge:bad_d_16", "edge:bad_d_-16", "edge:bad_step_16", "edge:bad_step_-2147483648"):
            self.assertIn(t, tags)

    def test_hand_rows(self):
        t = {(r["kernel"], r["tag"]): r for r in self.rows if r["tag"].startswith("edge:")}
        r = t["delayv", "edge:top_wrap"]                         # p = C24F, d = +1 reads C240, step +1 -> C240
        self.assertEqual(r["out"]["out"], r["inputs"]["buf"]["buf"][0])
        self.assertEqual(r["state"]["buf"]["ptr"], "0000c240")
        self.assertEqual(r["state"]["buf"]["buf"][15], F2)
        r = t["delayv", "edge:bottom_wrap"]                      # p = C240, d = -1 reads C24F, step -1 -> C24F
        self.assertEqual(r["out"]["out"], r["inputs"]["buf"]["buf"][15])
        self.assertEqual(r["state"]["buf"]["ptr"], "0000c24f")
        r = t["delayv", "edge:x_any_bits_stored"]                # x is only moved, never computed on
        self.assertEqual((r["outcome"], r["state"]["buf"]["buf"][5]), ("ok", "7fc00000"))
        r = t["fir8", "edge:p0"]                                 # 1/8*... oldest first: c[k] * hist[p+1+k]
        self.assertEqual(r["state"]["snap"], r["inputs"]["hist"]["buf"][1:] + ["41800000"])
        self.assertEqual(r["state"]["hist"]["ptr"], "0000c231")
        r = t["comb", "edge:p0"]                                 # p = C250 walks back to C25B
        self.assertEqual(r["state"]["buf"]["ptr"], "0000c25b")
        r = t["blockgain", "edge:all_ones"]
        self.assertEqual((r["out"]["y"], r["out"]["edge"]), ("41800000", "c0e00000"))   # 16; 1 + mat[99] (-8) = -7
        self.assertEqual(r["state"]["buf"], [F1] * 16)
        r = t["blockgain", "edge:buf0_overwritten"]
        self.assertEqual(r["outcome"], "ok")
        for tag, err in (("edge:mul_overflow", "unsupported_number"), ("edge:g_nan", "unsupported_number"),
                         ("edge:read_minus_zero", "unsupported_number"), ("edge:mul_underflow", "unsupported_number"),
                         ("edge:bad_p_c23f", "unsupported_state"), ("edge:bad_p_c250", "unsupported_state")):
            self.assertEqual(t["delayv", tag]["error"], err, tag)
        self.assertEqual(t["fir8", "edge:zero_first_product"]["error"], "unsupported_number")
        self.assertEqual(t["fir8", "edge:x_cancels_oldest"]["outcome"], "ok")
        self.assertEqual(t["comb", "edge:zero_sum"]["error"], "unsupported_number")
        self.assertEqual(t["comb", "edge:g_zero"]["outcome"], "ok")
        self.assertEqual(t["comb", "edge:g_zero_d_negative"]["error"], "unsupported_number")   # 0 * negative = -0
        self.assertEqual(t["blockgain", "edge:edge_zero_sum"]["error"], "unsupported_number")


if __name__ == "__main__":
    unittest.main()
