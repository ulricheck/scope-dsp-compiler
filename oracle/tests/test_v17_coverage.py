"""oracle.v17.coverage: DOMAIN_V17 coverage of lab.v17ops.v1, each case recomputed from the inputs.

- the op list: every Op of include/lab/contract_v17.hpp is either settling-safe or not; the safe set equals the
  DOMAIN_V17 section 3 list (typed again here) and the second method's set built by name;
- the three forms in rows: BIT SET / CLR with every mask class (only 0x00010000 accepted), loads with words
  differing in RND32 only / in other bits / in required-zero bits, unreadable addresses, settling before; each
  recomputed here (MODE1 after, flag set, status and unknown unchanged);
- the RND32-only domain: every accepted row changes MODE1 at most in bit 16; no required-zero bit is ever set;
- programs: each safe form after each MODE1 write (ok; the probe after it sees the new RND32), each unsafe form
  after each MODE1 write (unsupported_state at the follower, MODE1 already written, flag still set); the refusals in
  slot 1 and slot 2 of every delayed branch and as the last instruction of DO LCE / DO UNTIL / a nested loop
  (unsupported, nothing changed); the full sequence (save, set, settle, body, restore, settle) with the float
  results before (RND32 = 0), in the body (RND32 = 1) and after (RND32 = 0 again), the save word = the entry MODE1;
  the broken sequences; the flag at entry; the domain refusals;
- the rulings of DOMAIN_V17 section 3.1 (R17-1 error order, R17-2 conditions, R17-3 any loop end);
- the Ambiguous guards (Q17-1, Q17-2: what section 3.1 leaves open) fire on the cases the generator leaves out, and
  the second method calls them open as well.
"""
import re
import unittest

from common_v17 import ROOT, as_row, data_v17
import generate_v17 as g17
import v17_exact as v17
import v17_second as sec

US, UNS, BA = "unsupported_state", "unsupported", "bad_address"
RND32 = 1 << 16
TYPED_SAFE = ({"nop", "load_imm", "add_i32", "sub_i32", "add_ci_i32", "sub_ci_i32", "pass_i32", "comp_i32", "and_i32",
               "or_i32", "xor_i32", "not_i32", "min_i32", "max_i32", "clip_i32", "dm_load", "dm_store", "dm_load_abs",
               "dm_store_abs", "dm_load_post", "dm_store_post", "dm_load_pre", "dm_store_pre", "dm_load_post6",
               "dm_store_post6", "dm_load_pre6", "dm_store_pre6", "dag_load_imm", "dag_load_abs", "dag_store_abs",
               "modify"}
              | {f"{b}_{k}" for b in ("lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl", "btst",
                                      "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se") for k in "ri"})
PROBE = {0: "3fc00001", 1: "3fc00002"}             # R2 * R3 under RND32 = 0 / 1 (R12)


def enum_ops():
    text = (ROOT / "include" / "lab" / "contract_v17.hpp").read_text(encoding="utf-8")
    body = re.search(r"enum class Op \{(.*?)\};", text, re.S).group(1)
    body = re.sub(r"//[^\n]*", "", body)
    return [t.strip() for t in body.split(",") if t.strip()]


def ops_of(p):
    return [w["op"] for _, w in p["pm"]]


class CoverageV17(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v17()
        cls.rows, cls.progs = d["rows"], d["programs"]
        cls.k = [p for p in cls.progs if p["tag"].startswith("K:")]

    def test_op_list(self):
        ops = enum_ops()
        self.assertEqual(len(ops), len(set(ops)))
        self.assertEqual(ops[-3:], list(v17.NEW_OPS))
        self.assertEqual({o for o in ops if v17.settling_safe(o)}, TYPED_SAFE)
        self.assertEqual({o for o in ops if sec.safe(o)}, TYPED_SAFE)
        unsafe = set(ops) - TYPED_SAFE
        for o in unsafe:
            self.assertTrue(o.endswith("_f32") or o.startswith(("mf_", "float_", "jump", "call", "do_", "mode1_",
                                                                "bit_")) or o in ("mul_ssfr", "rts"), o)

    def test_form_rows(self):
        seen = set()
        for r in self.rows:
            if r["op"] not in v17.NEW_OPS:
                continue
            mode1, imm, st = int(r["mode1"], 16), int(r["imm"], 16), r["status_in"]
            unk = r["in"]["unknown"]
            if mode1 & 0xA003 or int(st, 16) & v17.mask_of(unk):
                want, new = US, None
                seen.add("before")
            elif r["settling"]:
                want, new = US, None
                seen.add("settling")
            elif r["op"] == "mode1_load_abs":
                regions = [{"first": int(g["first"], 16), "last": int(g["last"], 16), "readable": g["readable"]}
                           for g in r["regions"]]
                dm = {int(a, 16): int(v, 16) for a, v in r["dm_in"].items()}
                if imm not in dm or not any(g["readable"] and g["first"] <= imm <= g["last"] for g in regions):
                    want, new = BA, None
                    seen.add("load:ba")
                elif dm[imm] ^ mode1 not in (0, RND32):
                    want, new = US, None
                    seen.add("load:other" if not dm[imm] & 0xA003 else "load:required_zero")
                else:
                    want, new = "ok", dm[imm]
                    seen.add("load:same" if dm[imm] == mode1 else "load:rnd32")
            elif imm != RND32:
                want, new = US, None
                seen.add(f"{r['op']}:mask")
            else:
                want = "ok"
                new = mode1 | RND32 if r["op"] == "bit_set_mode1" else mode1 & ~RND32
                seen.add(f"{r['op']}:{'nochange' if new == mode1 else 'change'}")
            self.assertEqual(r["status"], want, r)
            if want == "ok":
                self.assertEqual((r["mode1_out"], r["settling_out"], r["status_out"], r["result"]["unknown"]),
                                 (f"{new:08x}", True, st, unk), r)
                self.assertEqual((r["result"], r["dm_out"], r["dag_out"]), ({"unknown": unk}, {}, {}), r)
        self.assertEqual(seen, {"before", "settling", "load:ba", "load:other", "load:required_zero", "load:same",
                                "load:rnd32", "bit_set_mode1:mask", "bit_clr_mode1:mask", "bit_set_mode1:change",
                                "bit_set_mode1:nochange", "bit_clr_mode1:change", "bit_clr_mode1:nochange"})
        masks = {int(r["imm"], 16) for r in self.rows if r["op"] == "bit_set_mode1" and r["tag"] == "M:bit"}
        self.assertTrue({0, RND32, 0x8000, 0x10001, 0x20000, 0xFFFFFFFF, 0x80000000} <= masks)

    def test_domain_rnd32_only(self):
        for r in self.rows:
            if r["status"] == "ok":
                self.assertIn(int(r["mode1_out"], 16) ^ int(r["mode1"], 16), (0, RND32), r)
                self.assertEqual(int(r["mode1_out"], 16) & 0xA003, 0, r)
        for p in self.progs:
            self.assertIn(int(p["state_out"]["mode1"], 16) ^ int(p["state_in"]["mode1"], 16), (0, RND32), p["tag"])

    def test_safe_and_unsafe_followers(self):
        ops = set(enum_ops())
        for writer in g17.WRITERS:
            safe = [p for p in self.k if p["tag"] == f"K:safe:{writer}"]
            unsafe = [p for p in self.k if p["tag"] == f"K:unsafe:{writer}"]
            self.assertEqual({ops_of(p)[1] for p in safe}, TYPED_SAFE)
            self.assertEqual({ops_of(p)[1] for p in unsafe}, ops - TYPED_SAFE)
            for p in safe:
                s = p["state_out"]
                self.assertEqual(p["status"], "ok", p["tag"])
                self.assertFalse(s["mode1_settling"])
                self.assertEqual(s["r"][12], PROBE[(int(s["mode1"], 16) >> 16) & 1], p)
                self.assertNotEqual(s["mode1"], p["state_in"]["mode1"])
            for p in unsafe:
                s = p["state_out"]
                self.assertEqual((p["status"], p["steps"], p["pc"]), (US, 1, "009001"), p["tag"])
                self.assertTrue(s["mode1_settling"])
                self.assertNotEqual(s["mode1"], p["state_in"]["mode1"])

    def test_refusals(self):
        slot = [p for p in self.k if p["tag"] == "K:slot"]
        kinds = set()
        for p in slot:
            ops = ops_of(p)
            if p["status"] == "ok":
                self.assertEqual(p["pm"][0][1]["cond"], "eq")
                continue
            i = next(i for i, o in enumerate(ops[1:3]) if o in v17.NEW_OPS) + 1
            kinds.add((ops[0], i, ops[i]))
            self.assertEqual((p["status"], p["steps"], int(p["pc"], 16)), (UNS, i, 0x9000 + i), p)
            self.assertEqual(p["state_out"]["mode1"], p["state_in"]["mode1"])
            self.assertEqual(p["state_out"]["slots"], 3 - i)
        self.assertEqual(len(kinds), 5 * 2 * 3)
        last = [p for p in self.k if p["tag"].startswith("K:loop:") and p["tag"].endswith(("last", "last_load"))]
        self.assertEqual(len(last), 5)
        for p in last:
            self.assertEqual((p["status"], p["state_out"]["mode1"]), (UNS, p["state_in"]["mode1"]), p["tag"])
            self.assertTrue(p["state_out"]["loop_stack"], p["tag"])
        for name, want in (("e1_safe", "ok"), ("e2", "ok"), ("first", "ok"), ("e1_unsafe", US), ("e1_store", US)):
            ps = [p for p in self.k if p["tag"].endswith(":" + name)]
            self.assertEqual(len(ps), 2, name)
            for p in ps:
                self.assertEqual(p["status"], want, p["tag"])

    def test_full_sequence(self):
        seq = [p for p in self.k if p["tag"] == "K:seq"]
        self.assertGreaterEqual(len(seq), 30)
        settles = set()
        for p in seq:
            s0, s1 = p["state_in"], p["state_out"]
            ops = ops_of(p)
            settles.add(ops[3])
            self.assertEqual(ops[1], "mode1_store_abs")
            self.assertIn(ops[2], ("bit_set_mode1", "mode1_load_abs"))
            self.assertEqual(p["status"], "ok", p)
            self.assertEqual(s1["mode1"], s0["mode1"] if ops[7] == "mode1_load_abs" else
                             f"{int(s0['mode1'], 16) & ~RND32:08x}")
            self.assertFalse(s1["mode1_settling"])
            self.assertEqual(s1["dm"]["0000c100"], s0["mode1"])            # the save word
            r0 = (int(s0["mode1"], 16) >> 16) & 1
            self.assertEqual(s1["r"][8], PROBE[r0], p)
            self.assertEqual(s1["r"][9], PROBE[1], p)
            self.assertEqual(s1["r"][12], PROBE[(int(s1["mode1"], 16) >> 16) & 1], p)
            if r0 == 0:
                self.assertEqual((s1["x"][8], s1["x"][9]), ("80", "00"))
        self.assertEqual(settles, {"nop", "load_imm", "add_i32", "lshift_i", "dm_load_post", "dm_store_abs", "modify",
                                   "dag_load_imm", "btst_r"})
        for p in self.k:
            if p["tag"] == "K:seq_broken" or p["tag"] == "K:call:rts_direct":
                self.assertEqual(p["status"], US, p["tag"])
                self.assertTrue(p["state_out"]["mode1_settling"])
        calls = {p["tag"]: p for p in self.k if p["tag"].startswith("K:call:")}
        for t in ("K:call:rts", "K:call:rts_db"):
            s = calls[t]["state_out"]
            self.assertEqual((calls[t]["status"], s["mode1"], s["r"][8], s["r"][9], s["r"][12]),
                             ("ok", "000014fc", PROBE[0], PROBE[1], PROBE[0]), t)
        self.assertEqual(calls["K:call:rts_db_restore_in_slot"]["status"], UNS)

    def test_entry_and_domain(self):
        for p in self.k:
            if p["tag"] == "K:entry":
                self.assertTrue(p["state_in"]["mode1_settling"])
                op = ops_of(p)[0]
                self.assertEqual(p["status"], "ok" if op in TYPED_SAFE else US, p)
                self.assertEqual(p["state_out"]["mode1_settling"], op not in TYPED_SAFE)
            if p["tag"] == "K:domain":
                self.assertIn(p["status"], (US, BA))
                self.assertEqual((p["steps"], p["state_out"]), (0, p["state_in"]))

    def test_rulings(self):
        """R17-1: the follower's field / register / bad_sequence error first, the settling refusal before every later
        error and before the condition; R17-2: a false condition; R17-3: the end of an outer loop."""
        first = {"add_f32": "bad_register", "mf_mul_add": "bad_register", "jump_pc6": UNS, "jump": UNS,
                 "do_until": "bad_sequence"}
        n = 0
        for p in self.k:
            if p["tag"].startswith("K:order:") and p["tag"].split(":")[2] in ("set", "load1"):
                w = p["pm"][1][1]
                want = first.get(w["op"], US)
                if w["op"] == "do_lce":
                    want = UNS if int(w["count"], 16) >= 1 << 16 else US
                self.assertEqual((p["status"], p["steps"]), (want, 1), p["tag"])
                self.assertTrue(p["state_out"]["mode1_settling"])
                n += 1
            elif p["tag"] == "K:order:entry_slot":
                self.assertEqual(p["status"], US if p["pm"][0][1]["op"] == "mul_f32" else "bad_sequence", p["tag"])
                n += 1
            elif p["tag"] == "K:order:entry_loop":
                self.assertEqual(p["status"], US)
                n += 1
            elif p["tag"] == "K:loop:outer_end_entry":
                op = p["pm"][0][1]["op"]
                self.assertEqual(p["status"], UNS if op in v17.NEW_OPS else "ok", p["tag"])
                n += 1
        self.assertEqual(n, 24 + 4 + 2 + 3)
        r = [r for r in self.rows if r["tag"] == "hand" and r["settling"] and r["op"] == "add_i32" and r["cond"] == "eq"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["status"], r[0]["computed"], r[0]["settling_out"]), ("ok", False, False))   # R17-2

    def test_ambiguous_guards(self):
        W = v17.word
        cases = []
        # Q17-1: the settling refusal against the R15-5 bound
        top = 0xFFFFFF
        cases.append(g17.k_machine({top - 1: g17.SET, top: g17.PROBE(9)}, pc=top - 1))
        # Q17-2: the slot / loop-end refusal against the form's own error; with the settling refusal
        cases.append(g17.k_machine({0x9000: W(op="jump", imm=0x9008, delayed=True),
                                    0x9001: W(op="bit_set_mode1", imm=0)}))
        cases.append(g17.k_machine({0x9000: W(op="do_lce", imm=3, count=2), 0x9001: W(), 0x9002: g17.SET,
                                    0x9003: g17.CLR}))
        for c in cases:
            p = g17.prog("x", c, 0x9010, 10)
            with self.assertRaises(v17.Ambiguous):
                g17.prog_row(p)
            S = g17.dec_state(p["state_in"], g17.g13.dec_pm(p["pm"]))
            with self.assertRaises(sec.Open):
                sec.run_program(S, 0x9010, 10)
        # ruled by R17-1 (no longer held back): settling against a bad register
        r = g17.mk("add_f32", {2: g17.ONE}, rn=1, rx=2, ry=16, settling=True)
        ins, m = g17.machine(dict(r, tag="x"))
        with self.assertRaises(v17.Rejected) as e:
            v17.execute(ins, m)
        self.assertEqual(e.exception.error, "bad_register")
        self.assertEqual(sec.row(ins, m, True, as_row)["status"], "bad_register")


if __name__ == "__main__":
    unittest.main()
