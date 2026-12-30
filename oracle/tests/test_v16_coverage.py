"""oracle.v16.coverage: DOMAIN_V16 coverage of lab.v16ops.v1, each case recomputed from the inputs.

- S1: mul_ssfr rows in every DOMAIN_V2 region (in, a, b with T even and odd, c with T = 0 and T = -1, b and c),
  results of both signs and zero in b and c; R recomputed as floor((2xy + 2^31) / 2^32), minus 1 on an exact tie
  with an odd result (a third formulation); mn = R < 0, mv = mu = mi = 0, every other flag and unknown unchanged;
  (a) unsupported_number;
- C1 rows: every Z form with IF SZ and IF NOT SZ and sz 1, 0 and unknown: unknown -> unsupported_state unless the
  checks before the condition fail; false -> nothing computed, status unchanged; true -> the unconditional outcome;
- F1 rows: every shifter op with sz 1 / 0 / unknown before: sz unknown after unless BTST; BTST at every count
  0..127 (register and immediate, bit set and clear): sz = (p > 31 or bit clear), sv = (p > 31), ss = 0, known;
- programs: BTST at every count 0..127 in both forms followed by a reader; every reader with both conditions and
  sz 0 and 1; a true reader equals the same program with the condition TRUE, a false one (no ELSE) equals the program
  without the reader (nop); ELSE readers compute exactly when false; sz unknown -> unsupported_state at the reader;
  DO UNTIL SZ / NOT SZ unsupported; the R15-5 programs.
"""
import collections
import json
import unittest

from common_v16 import data_v16, flags
import generate_v12 as g12
import generate_v13 as g13
import generate_v16 as g16
import v16_exact as v16

SIGN, M32 = 0x80000000, 0xFFFFFFFF
MULF = ("mn", "mv", "mu", "mi")
OTHER = [f for f in v16.FLAG_NAMES if f not in MULF]
REGIONS = {"S:in", "S:a", "S:b:even", "S:b:odd", "S:c:t0", "S:c:tm1", "S:bc:t0", "S:bc:tm1"}


def s32(v):
    return v - (1 << 32) if v & SIGN else v


def ssfr3(x, y):
    m = 2 * s32(x) * s32(y) + (1 << 31)
    r = m >> 32
    if m & M32 == 0 and r & 1:
        r -= 1
    return r


def region3(x, y):
    if x == SIGN and y == SIGN:
        return "S:a"
    q, f = divmod(2 * s32(x) * s32(y), 1 << 32)
    tie, small = f == 1 << 31, q in (0, -1) and f
    if tie:
        return ("S:bc:" if small else "S:b:") + (("t0" if q == 0 else "tm1") if small else ("odd" if q & 1 else "even"))
    if small:
        return "S:c:" + ("t0" if q == 0 else "tm1")
    return "S:in"


class CoverageV16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = data_v16()
        cls.rows, cls.progs = d["rows"], d["programs"]

    def test_ssfr(self):
        seen = collections.Counter()
        signs = collections.defaultdict(set)
        for r in self.rows:
            if r["op"] != "mul_ssfr" or r["cond"] != "always" or r["status"] == "unsupported_register":
                continue
            ins, m = g12.machine(r)
            x, y = m["r"][ins["rx"]], m["r"][ins["ry"]]
            reg = region3(x, y)
            if r["tag"] in REGIONS:
                self.assertEqual(r["tag"], reg, r)
            seen[reg] += 1
            if reg == "S:a":
                self.assertEqual(r["status"], "unsupported_number", r)
                continue
            self.assertEqual(r["status"], "ok", r)
            want = ssfr3(x, y)
            signs[reg.split(":")[1]].add((want > 0) - (want < 0))
            self.assertEqual(r["result"][f"R{ins['rn']}"], f"{want & M32:08x}", r)
            self.assertEqual(r["result"][f"X{ins['rn']}"], "00", r)
            fo = flags(r["status_out"], r["result"]["unknown"], v16.FLAG_NAMES)
            fi = flags(r["status_in"], r["in"]["unknown"], v16.FLAG_NAMES)
            self.assertEqual([fo[f] for f in MULF], [int(want < 0), 0, 0, 0], r)
            self.assertEqual([fo[f] for f in OTHER], [fi[f] for f in OTHER], r)
        for reg in REGIONS:
            self.assertGreaterEqual(seen[reg], 1 if reg in ("S:a",) else 4, reg)
        for reg in ("b", "c", "bc"):
            self.assertEqual(signs[reg] >= ({0} if reg == "bc" else {-1, 1}), True, (reg, signs[reg]))
        self.assertEqual(signs["c"], {-1, 0, 1})

    def test_sz_conditions_rows(self):
        groups = collections.Counter()
        for r in self.rows:
            if r["cond"] not in v16.SZ_CONDS:
                continue
            ins, m = g12.machine(r)
            sz_unknown = "sz" in r["in"]["unknown"]
            sz = bool(int(r["status_in"], 16) & v16.B["sz"])
            try:
                base = v16.execute(dict(ins, cond="always"), m)
                base_err = None
            except v16.Rejected as e:
                base, base_err = None, e.error
            pre = None
            try:
                v16.execute(dict(ins, cond="eq"), dict(m, status=m["status"] & ~1, unknown=m["unknown"] & ~1))
            except v16.Rejected as e:
                pre = e.error
            if pre is not None:
                self.assertEqual(r["status"], pre, r)
            elif sz_unknown:
                self.assertEqual(r["status"], "unsupported_state", r)
            elif sz == (r["cond"] == "sz"):
                if base_err:
                    self.assertEqual(r["status"], base_err, r)
                else:
                    self.assertEqual(r["result"]["unknown"], v16.names(base["unknown"]), r)
                    self.assertEqual(r["status_out"], f"{base['status']:06x}", r)
                    self.assertTrue(r["computed"], r)
            else:
                self.assertEqual((r["status"], r["computed"], r["status_out"]), ("ok", False, r["status_in"]), r)
                self.assertEqual(r["result"]["unknown"], r["in"]["unknown"], r)
            if r["tag"].startswith("Z:"):
                groups[(r["op"], r["cond"], "U" if sz_unknown else int(sz))] += 1
        ops = {k[0] for k in groups}
        self.assertGreaterEqual(len(ops), 18)
        for op in ops:
            for c in v16.SZ_CONDS:
                for s in (0, 1, "U"):
                    self.assertGreater(groups[(op, c, s)], 0, (op, c, s))

    def test_sz_after_shifter_rows(self):
        ops = collections.defaultdict(set)
        counts = collections.defaultdict(set)
        f5 = set()
        for r in self.rows:
            if r["op"] not in v16.v10.OP_NAMES or r["status"] != "ok" or not r["computed"]:
                continue
            ins, m = g12.machine(r)
            before = "U" if "sz" in r["in"]["unknown"] else int(bool(int(r["status_in"], 16) & v16.B["sz"]))
            ops[r["op"]].add(before)
            fo = flags(r["status_out"], r["result"]["unknown"], ("sv", "sz", "ss"))
            if not r["op"].startswith("btst"):
                self.assertEqual(fo["sz"], "U", r)
                continue
            p = s32(m["r"][ins["ry"]]) if r["op"] == "btst_r" else (ins["imm"] & 0xFF)
            if not 0 <= p <= 127:                          # R16-1: btst_r keeps F5, sz known
                self.assertEqual(r["op"], "btst_r", r)
                self.assertEqual(fo, {"sv": 1, "sz": 1, "ss": 0}, r)
                self.assertEqual(r["result"], {"unknown": r["result"]["unknown"]}, r)
                f5.add(p)
                continue
            x = m["r"][ins["rx"]]
            bit = p < 32 and (x >> p) & 1
            self.assertEqual(fo, {"sv": int(p > 31), "sz": int(not bit), "ss": 0}, r)
            counts[r["op"]].add((p, bool(bit)))
        self.assertEqual(len(ops), 30)
        self.assertTrue({-1, -128, 128, 256, -(1 << 31)} <= f5, f5)
        for op, s in ops.items():
            self.assertEqual(s, {0, 1, "U"}, op)
        for op in ("btst_r", "btst_i"):
            self.assertEqual({p for p, _ in counts[op]}, set(range(128)), op)
            self.assertEqual({p for p, b in counts[op] if b}, set(range(32)), op)

    def reader(self, p):
        pm = g13.dec_pm(p["pm"])
        a = g16.P0 + (2 if p["tag"].startswith(("Z:unknown:shift", "Z:cond_shift", "Z:keep")) else 1)
        return a, pm

    def test_btst_programs(self):
        seen = collections.defaultdict(set)
        cross = set()
        for p in self.progs:
            if not p["tag"].startswith(("Z:count", "Z:cross")):
                continue
            a, pm = self.reader(p)
            btst, w = pm[g16.P0], pm[a]
            r = [int(v, 16) for v in p["state_in"]["r"]]
            pos = r[1] if btst["op"] == "btst_r" else btst["imm"]
            seen[btst["op"]].add(pos)
            sz = pos > 31 or not (r[0] >> pos) & 1
            taken = sz == (w["cond"] == "sz")
            name = next(n for n, (f, _) in g16.READERS.items() if f(w["cond"], a) == w)
            cross.add((name, w["cond"], sz))
            self.assertEqual(p["status"], "ok", p["tag"])
            stack = list(g16.READERS[name][1])

            def rerun(word):
                pm2 = dict(pm)
                pm2[a] = word
                M = g13.dec_state(p["state_in"], pm2)
                v16.run(M, int(p["stop_pc"], 16), p["max_steps"])
                return g13.enc_state(M)
            if w["else"]:
                comp = dict(w, op=w["cop"], cond="always", cop="nop", imm=0, delayed=False, **{"else": False})
                comp = {k: comp[k] for k in v16.INS_FIELDS}
                want = rerun(dict(w, cond="always", cop="nop", **{"else": False})) if taken else rerun(comp)
            else:
                want = rerun(dict(w, cond="always")) if taken else rerun(v16.word())
            out, ref = dict(p["state_out"]), dict(want)
            self.assertEqual(out, ref, (p["tag"], name, w["cond"], sz, stack))
        self.assertEqual(seen["btst_r"], set(range(128)))
        self.assertEqual(seen["btst_i"], set(range(128)))
        for name in g16.READERS:
            for c in v16.SZ_CONDS:
                for sz in (False, True):
                    self.assertIn((name, c, sz), cross)

    def test_unknown_and_do_until(self):
        n = collections.Counter()
        for p in self.progs:
            t = p["tag"]
            if t.startswith("Z:unknown"):
                a, _ = self.reader(p)
                self.assertEqual((p["status"], p["pc"]), ("unsupported_state", f"{a:06x}"), t)
                self.assertEqual(p["steps"], a - g16.P0, t)
                n["unknown"] += 1
            elif t == "Z:do_until":
                self.assertEqual((p["status"], p["steps"], p["pc"]), ("unsupported", 1, f"{g16.P0 + 1:06x}"), t)
                n["do"] += 1
            elif t == "Z:f5":
                # R16-1: after btst_r with p outside 0..127, sz = sv = 1 known: the program runs exactly as with p = 32
                si = json.loads(json.dumps(p["state_in"]))
                si["r"][1] = "00000020"
                M = g13.dec_state(si, g13.dec_pm(p["pm"]))
                e, steps, pc = v16.run(M, int(p["stop_pc"], 16), p["max_steps"])
                so = g13.enc_state(M)
                so["r"][1] = p["state_in"]["r"][1]
                self.assertEqual((p["status"], p["steps"], p["pc"], p["state_out"]), (e, steps, f"{pc:06x}", so), t)
                self.assertNotEqual(p["status"], "unsupported_state", t)
                n["f5"] += 1
            elif t == "Z:r15_5":
                n[p["status"]] += 1
        self.assertEqual(n["unknown"], 2 * 2 * len(g16.READERS))
        self.assertEqual(n["do"], 2)
        self.assertGreater(n["f5"], 100)
        self.assertGreaterEqual(n["bad_address"], 10)


if __name__ == "__main__":
    unittest.main()
