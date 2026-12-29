"""oracle.v13.coverage: DOMAIN_V13 section 5 coverage of lab.v13ops.v1.

- every F rule on both sides of each boundary (tags F<k>:<side>, each side recomputed from the inputs), the
  HYP cases, and the "not changed" cases (nc:*), which v0.13 still rejects or still reports unknown;
- MM-002 rows where v0.12 and v0.13 differ (ashift sv) and or_ashift_r sv now unknown;
- B1 and B3 with each condition true, false and unknown-dependent; B2 L = 0, wrap up, wrap down, M = L,
  M = -L and I7 (unsupported_state);
- B4 programs: the flag written at e - 3, e - 2, e - 1, e; 3- and 4-instruction bodies; nesting inside a
  counter loop; e < P + 3 (bad_sequence); an unknown flag at the e - 2 test (unsupported_state, the state
  of the failing step); every error class in rows or programs.
"""
import collections
import unittest

from common_v13 import data_v13
import generate_v12 as g12
import v12_exact as v12
import v13_exact as v13

TERMS = v13.TERMS


def sv_of(row):
    if row["status"] != "ok":
        return None
    if "sv" in row["result"]["unknown"]:
        return "U"
    return int(bool(int(row["status_out"], 16) & v13.B["sv"]))


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


class CoverageV13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v13()
        cls.rows = [r for r in d["rows"] if not r["tag"].startswith(("v12:", "draw"))]
        cls.progs = d["programs"]
        cls.by = collections.defaultdict(list)
        for r in cls.rows:
            cls.by[r["tag"]].append(r)
        cls.pby = collections.defaultdict(list)
        for p in cls.progs:
            cls.pby[p["tag"]].append(p)

    def tags(self, prefix):
        return {t for t in self.by if t.startswith(prefix)}

    def test_f_sides(self):
        want = {"F1": {"F1:sv1", "F1:sv0", "F1:nle0"}, "F2": {"F2:unknown", "F2:nle0", "F2:le_m32"}, "F2i": {"F2i:pos", "F2i:nle0"},
                "F3": {"F3:pos", "F3:nle0", "F3:pos:big", "F3:nle0:big"}, "F4": {"F4:in", "F4:out"},
                "F5": {"F5:inside", "F5:lifted"}, "F6": {"F6:len_ge1", "F6:len0_le32", "F6:len0_gt32"},
                "F7": {"F7:inside", "F7:unknown"}, "F8": {"F8:pos", "F8:neg", "F8:inside", "F8"},
                "F9": {"F9:lifted", "F9:inside", "F9:rnd32_1"}, "F10": {"F10:pos", "F10:neg", "F10:neg:q13_2", "F10:rnd32_1"},
                "F11": {"F11:obs", "F11:hyp"}}
        for k, tags in want.items():
            self.assertEqual(self.tags(k + ":") | ({k} & set(self.by)), tags, k)
            for t in tags:
                self.assertGreaterEqual(len(self.by[t]), 6, t)

    def test_shifter_sides(self):
        for r in self.by["F1:sv1"] + self.by["F1:sv0"] + self.by["F1:nle0"]:
            x, n = int(r["in"]["R0"], 16), s32(int(r["in"]["R1"], 16))
            fits = -(1 << 31) <= s32(x) * (2 ** min(n, 40) if n > 0 else 1) < (1 << 31)
            want = 0 if n <= 0 or x == 0 else int(not fits)
            self.assertEqual(sv_of(r), want, r)
            self.assertEqual(r["tag"], "F1:nle0" if n <= 0 else "F1:sv1" if want else "F1:sv0")
        for r in self.by["F2:unknown"]:
            self.assertEqual(sv_of(r), "U", r)
        for r in self.by["F2:nle0"]:
            self.assertEqual(sv_of(r), 0, r)
        for r in self.by["F2:le_m32"] + self.by["F2i:pos"]:                # A13-1, A13-2
            self.assertEqual(sv_of(r), "U", r)
        for r in self.by["F2i:nle0"]:
            self.assertEqual(sv_of(r), 0, r)
        for t in ("F3:pos", "F3:pos:big", "F3:nle0", "F3:nle0:big"):
            for r in self.by[t]:
                self.assertEqual(sv_of(r), int(":pos" in t + ":"), r)
        for r in self.by["F4:in"] + self.by["F4:out"]:
            self.assertEqual(sv_of(r), int(r["tag"] == "F4:out"), r)
        for r in self.by["F5:lifted"]:
            self.assertEqual((sv_of(r), r["result"], int(r["status_out"], 16) & v13.B["sz"] != 0),
                             (1, {"unknown": r["in"]["unknown"]}, True), r)
        for r in self.by["F6:len0_gt32"] + self.by["F7:unknown"]:
            self.assertEqual(sv_of(r), "U", r)
        for r in self.by["F6:len0_le32"] + self.by["F7:inside"]:
            self.assertEqual(sv_of(r), 0, r)
        for r in self.by["F6:len_ge1"]:
            y = int(r["in"]["R1"], 16)
            self.assertEqual(sv_of(r), int((y & 0x3F) + ((y >> 6) & 0x3F) > 32), r)
        for r in self.rows:
            if r["status"] == "ok" and r["op"] in v12.v10.OP_NAMES:
                self.assertFalse(int(r["status_out"], 16) & v13.B["ss"], r)
                self.assertNotIn("ss", r["result"]["unknown"], r)

    def test_mm002_and_or_ashift(self):
        down = up = became_unknown = 0
        for r in self.by["F1:sv1"] + self.by["F1:sv0"] + self.by["F2:unknown"]:
            ins, m = g12.machine(r)
            try:
                o = v12.execute(ins, m)
            except v12.Rejected:
                continue
            old = "U" if o["unknown"] & v13.B["sv"] else int(bool(o["status"] & v13.B["sv"]))
            down += r["op"] == "ashift_r" and old == 1 and sv_of(r) == 0
            up += r["op"] == "ashift_r" and old == "U"
            became_unknown += r["op"] == "or_ashift_r" and old == 1
        self.assertGreater(down, 10)
        self.assertGreater(up, 10)
        self.assertGreater(became_unknown, 50)

    def test_f8_f10_values(self):
        for r in self.by["F8:pos"]:
            st, u = int(r["status_out"], 16), r["result"]["unknown"]
            self.assertEqual(st & (v13.B["an"] | v13.B["av"] | v13.B["ai"]), v13.B["av"] | v13.B["ai"], r)
            for f in ("avs", "ais"):
                self.assertEqual(f in u, not int(r["status_in"], 16) & v13.B[f], r)
        for r in self.by["F8:neg"]:
            st = int(r["status_out"], 16)
            self.assertEqual(st & (v13.B["an"] | v13.B["av"] | v13.B["ai"]), v13.B["an"], r)
            self.assertEqual(set(r["result"]["unknown"]), set(r["in"]["unknown"]), r)
        for r in self.by["F9:lifted"]:
            self.assertEqual(r["status"], "ok", r)
            self.assertTrue(int(r["status_out"], 16) & v13.B["mn"], r)
        for r in self.by["F10:pos"]:
            st, u = int(r["status_out"], 16), set(r["result"]["unknown"])
            self.assertEqual(st & v13.MUL_ASTAT, v13.B["mv"], r)
            self.assertEqual(u & {"mn", "mv", "mu", "mi"}, set(), r)
            for f in ("mus", "mis"):
                self.assertEqual(f in u, f in r["in"]["unknown"], r)
        for r in self.by["F10:neg"] + self.by["F10:neg:q13_2"]:      # ruling Q13-2: v0.12 L8 unchanged
            u, st_in = set(r["result"]["unknown"]), int(r["status_in"], 16)
            self.assertTrue(u >= {"mn", "mv", "mu", "mi"}, r)
            for f in ("mvs", "mus", "mis"):
                one = bool(st_in & v13.B[f]) and f not in r["in"]["unknown"]
                self.assertEqual(f in u, not one, (f, r))
                self.assertEqual(bool(int(r["status_out"], 16) & v13.B[f]), one, (f, r))
        self.assertTrue(any(not int(r["status_in"], 16) & v13.B["mus"] and "mus" not in r["in"]["unknown"]
                            for r in self.by["F10:neg:q13_2"]))
        for r in self.by["F10:rnd32_1"] + self.by["F9:rnd32_1"]:
            if r["status"] == "ok":                   # not an L7 / L8 case under RND32 = 1 (x flushed)
                self.assertNotIn("mn", r["result"]["unknown"])

    def test_not_changed(self):
        want = {"nc:imm": None, "nc:fix_above": "unsupported_number", "nc:overflow_written": "unsupported_number",
                "nc:rnd32_1": "unsupported_number", "nc:m_minus_l": "unsupported_state", "nc:i7": "unsupported_state",
                "nc:neg0_operand": "unsupported_number", "nc:rot": None}
        self.assertEqual(self.tags("nc:"), set(want))
        for t, err in want.items():
            for r in self.by[t]:
                ins, m = g12.machine(r)
                if err is not None:
                    self.assertEqual(r["status"], err, r)
                # every not-changed row equals v0.12 (where v0.12 executes the op)
                if r["op"] in ("modify",):
                    continue
                try:
                    o = v12.execute(ins, m)
                    self.assertEqual(r["status"], "ok", r)
                    self.assertEqual(int(r["status_out"], 16), o["status"], r)
                    self.assertEqual(v13.mask_of(r["result"]["unknown"]), o["unknown"], r)
                except v12.Rejected as e:
                    self.assertEqual(r["status"], e.error, r)
        # lshift_i keeps sv = (n > 0) for x = 0 (V10); ashift_i / or_ashift_i are F2i
        self.assertTrue(any(r["op"] == "lshift_i" and r["in"]["R0"] == "00000000" and sv_of(r) == 1
                            for r in self.by["nc:imm"]))
        self.assertFalse({r["op"] for r in self.by["nc:imm"]} & {"ashift_i", "or_ashift_i"})

    def test_b2(self):
        for t in ("linear", "wrap_up", "wrap_down", "inside", "m_eq_l"):
            rows = self.by[f"B2:{t}"]
            self.assertGreaterEqual(len(rows), 6, t)
            for r in rows:
                self.assertEqual(r["status"], "ok", r)
                self.assertEqual((r["result"]["unknown"], r["status_out"]), (r["in"]["unknown"], r["status_in"]))
                a, b = r["ireg"], r["mreg"]
                i, mm = int(r["dag_in"][f"I{a}"], 16), s32(int(r["dag_in"][f"M{b}"], 16))
                ln, base = int(r["dag_in"][f"L{a}"], 16), int(r["dag_in"][f"B{a}"], 16)
                new = int(r["dag_out"][f"I{a}"], 16)
                if t == "linear":
                    self.assertEqual(new, (i + mm) % (1 << 32))
                else:
                    self.assertTrue(base <= new < base + ln)
                    self.assertEqual((new - i - mm) % ln, 0)
                    if t == "wrap_up":
                        self.assertEqual(new, i + mm - ln)
                    if t == "wrap_down":
                        self.assertEqual(new, i + mm + ln)
                    if t == "m_eq_l":
                        self.assertEqual(new, i)
        for t in ("m_minus_l", "m_range", "i7", "i_outside", "l_max", "b_plus_l", "mode1", "noncanonical"):
            for r in self.by[f"B2:{t}"]:
                self.assertEqual(r["status"], "unsupported_state", r)
        for r in self.by["B2:bad_register"]:
            self.assertEqual(r["status"], "bad_register", r)

    def test_b3(self):
        for cond in TERMS:
            labels = {t.split(":")[2] for t in self.by if t.startswith(f"B3:{cond}:")}
            self.assertGreaterEqual(labels, {"true", "false", "unknown"}, cond)
            for op in ("dm_load_post", "dm_store_post"):
                for lab in ("true", "false", "unknown"):
                    self.assertTrue(any(r["op"] == op for r in self.by[f"B3:{cond}:{lab}"]), (cond, op, lab))
        for t, rows in self.by.items():
            if not t.startswith("B3:"):
                continue
            parts = t.split(":")
            for r in rows:
                if parts[2] == "false" and parts[-1] != "bad_register":
                    self.assertEqual((r["status"], r["computed"], r["dag_out"], r["dm_out"]), ("ok", False, {}, {}), r)
                if parts[2] in ("unknown", "unsupported"):
                    self.assertEqual(r["status"], "unsupported_state", r)
                if parts[2] == "true" and len(parts) == 3:
                    self.assertEqual((r["status"], r["computed"]), ("ok", True), r)
                    a = r["ireg"]
                    if r["dag_in"][f"M{r['mreg']}"] != r["dag_in"][f"L{a}"]:        # M = L keeps I (L9)
                        self.assertNotEqual(r["dag_out"][f"I{a}"], r["dag_in"][f"I{a}"], r)
                if parts[-1] == "bad_register":
                    self.assertEqual(r["status"], "bad_register", r)
                if parts[2] == "true" and parts[-1] in ("i_outside", "m_minus_l", "m_range", "i7"):
                    self.assertEqual(r["status"], "unsupported_state", r)

    def test_b1(self):
        for cond in TERMS:
            for lab in ("true", "false", "unknown"):
                ps = self.pby[f"B1:{cond}:{lab}"]
                self.assertTrue(ps, (cond, lab))
                for p in ps:
                    w = p["pm"][0][1]
                    p0 = int(p["state_in"]["pc"], 16)
                    tgt = p0 + (int(w["imm"], 16) - 64 if int(w["imm"], 16) & 0x20 else int(w["imm"], 16))
                    if lab == "unknown":
                        self.assertEqual((p["status"], p["steps"], p["state_out"]),
                                         ("unsupported_state", 0, p["state_in"]), p)
                        continue
                    self.assertEqual((p["status"], p["steps"]), ("step_limit", 1), p)
                    s_in, s_out = p["state_in"], p["state_out"]
                    if lab == "false":
                        self.assertEqual(s_out, dict(s_in, pc=f"{p0 + 1:06x}"), p)
                    else:
                        self.assertEqual(int(s_out["pc"], 16), tgt, p)
                        self.assertTrue(s_out["r"] != s_in["r"] or s_out["status"] != s_in["status"]
                                        or s_out["unknown"] != s_in["unknown"], p)
        # the cop's own errors, only when executed; range after the compute; delayed; slot; loop
        for cond, lab in (("eq", "true"), ("ge", "true")):
            self.assertEqual(self.pby[f"B1:{cond}:{lab}:cop_error"][0]["status"], "unsupported_number")
            self.assertEqual(self.pby[f"B1:{cond}:{lab}:target_range"][0]["status"], "unsupported_state")
        for cond, lab in (("eq", "false"), ("ge", "false")):
            self.assertEqual(self.pby[f"B1:{cond}:{lab}:cop_error"][0]["status"], "step_limit")
        for t in ("B1:eq:true:delayed", "B1:eq:false:delayed"):
            self.assertEqual(self.pby[t][0]["status"], "unsupported")
        self.assertEqual(self.pby["B1:slot"][0]["status"], "bad_sequence")
        self.assertEqual(self.pby["B1:in_loop"][0]["status"], "unsupported_state")

    def test_b4(self):
        for d in ("e-3", "e-2", "e-1", "e"):
            for n in (3, 4):
                if (d, n) == ("e-3", 3):
                    continue
                ps = self.pby[f"B4:flag_{d}:len{n}"]
                self.assertTrue(ps, (d, n))
                for p in ps:
                    self.assertEqual(p["status"], "ok", p)
                    self.assertEqual(p["state_out"]["loop_stack"], [], p)
        # the writer's position changes the pass count for the same k (the test reads the status before e - 2)
        counts = collections.defaultdict(set)
        for t, ps in self.pby.items():
            if t.startswith("B4:flag_"):
                for p in ps:
                    k = int(p["state_in"]["r"][1], 16).bit_length()
                    counts[k].add(int(p["state_out"]["dag"]["I1"], 16) - int(p["state_out"]["dag"]["B1"], 16))
        for k in (1, 2, 3):
            self.assertTrue({k + 1, k + 2} <= counts[k] <= {k, k + 1, k + 2}, (k, counts[k]))
        for t in ("B4:nest_in_counter", "B4:counter_in_until", "B4:until_in_until"):
            self.assertTrue(all(p["status"] == "ok" for p in self.pby[t]), t)
        for p in self.pby["B4:short_body"]:
            self.assertEqual((p["status"], p["steps"], p["state_out"]), ("bad_sequence", 0, p["state_in"]))
        for p in self.pby["B4:unknown_at_test"]:
            self.assertEqual(p["status"], "unsupported_state", p)
            self.assertTrue(p["state_out"]["loop_stack"], p)
        self.assertEqual(self.pby["B4:known_at_test"][0]["status"], "ok")
        self.assertEqual(self.pby["B4:unread_unknown"][0]["status"], "ok")
        for term in TERMS:
            self.assertTrue(any(p["status"] == "ok" for p in self.pby[f"B4:cond:{term}"]), term)
        self.assertTrue(any(L["ending"] for p in self.pby["B4:partial"] for L in p["state_out"]["loop_stack"]))
        want = {"B4:field": "unsupported", "B4:slot": "bad_sequence", "B4:loop_stack_full": "unsupported_state",
                "B4:nesting": "unsupported_state", "B4:pc_stack_full": "unsupported_state",
                "B4:end_range": "unsupported_state", "B4:error_at_e-2": "unsupported_number",
                "B4:branch_in_loop": "unsupported_state", "B4:mode1": "unsupported_state",
                "B4:cond_state": "unsupported_state", "B4:step_limit": "step_limit"}
        for t, e in want.items():
            self.assertTrue(self.pby[t], t)
            for p in self.pby[t]:
                self.assertEqual(p["status"], e, p)
        self.assertEqual({p["status"] for p in self.pby["B4:end_top"]}, {"bad_address", "step_limit"})

    def test_rulings(self):
        """A13-3 ... A13-6 (DOMAIN_V13 "Rulings") as programs; A13-1 / A13-2 are the F2 / F2i rows."""
        want = {"A13-3:short_body": {"bad_sequence"}, "A13-3:before_loop_stack": {"bad_sequence"},
                "A13-3:before_pc_stack": {"bad_sequence"}, "A13-3:before_nesting": {"bad_sequence"},
                "A13-3:end_range": {"unsupported_state"},
                "A13-4:bad_register": {"unsupported_state", "bad_register"},
                "A13-4:unsupported_number": {"unsupported_state", "unsupported_number"},
                "A13-4:unsupported": {"unsupported_state", "unsupported"},
                "A13-5:counter_ending": {"ok"}, "A13-5:until_remaining": {"ok"},
                "A13-5:until_remaining_ending": {"ok"}, "A13-5:invalid_term": {"unsupported_state"},
                "A13-5:slot_pending": {"step_limit"}, "A13-5:no_slot": {"unsupported_state"},
                "A13-6:modify_ignored": {"step_limit"}, "A13-6:do_until_ignored": {"step_limit"},
                "A13-6:do_until_rx": {"unsupported"}}
        for k in ("cop", "delayed", "count", "else", "dag", "cond"):
            want[f"A13-6:modify_{k}"] = {"unsupported"}
        for t, st in want.items():
            self.assertEqual({p["status"] for p in self.pby[t]}, st, t)
        for p in self.pby["A13-3:short_body"] + self.pby["A13-3:before_loop_stack"]:
            self.assertEqual((p["steps"], p["state_out"]), (0, p["state_in"]), p)
        for p in self.pby["A13-4:bad_register"]:          # the unknown-az one fails at the test
            self.assertEqual(p["status"] == "unsupported_state", "az" in p["state_in"]["unknown"], p)

    def test_error_classes(self):
        seen = {r["status"] for r in self.rows} | {p["status"] for p in self.progs}
        self.assertGreaterEqual(seen, {"ok", "unsupported", "bad_register", "unsupported_number", "bad_address",
                                       "unsupported_state", "step_limit", "bad_sequence"})


if __name__ == "__main__":
    unittest.main()
