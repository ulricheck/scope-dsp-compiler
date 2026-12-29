#!/usr/bin/env python3
"""integration.studio.t3r3.model (D-040): the T3 round 3 form probes (OBS) against explicit rules.

Rules (each checked on both slot halves of every row; alternatives that the record rules out are listed):
  HV-par       IF c JUMP (PC, n), compute: the compute executes only when c holds (r2 = 11 / 110).
               Ruled out: compute always executed (111 when not taken).
  HV-modwrap   MODIFY(Ia, Mb) wraps like a circular postmodify: I = I + M; one wrap by L (DOMAIN_V9).
               Ruled out: no wrap.
  HV-condmove  IF c Type 3 load/store: when c is false there is no access and no postmodify.
               Ruled out: postmodify regardless of c.
  HV-lcnt      CURLCNTR at e-2 of pass p (0-based) = k - p; at e-1 = k - p - 1, except on the last pass,
               where the counter stack has popped and CURLCNTR reads 0xFFFFFFFF (no enclosing loop).
               After the loop LCNTR reads 1 and CURLCNTR 0xFFFFFFFF (recorded constants).
  HV-dot       DO UNTIL c: the test at e-2 of each pass sees the flags as they stand before the e-2 instruction
               executes (written at e-3 or earlier in this pass, or at e-2/e-1/e in the previous pass); the loop
               ends after the pass whose test is true.
               Ruled out: the test sees e-2's own result; one extra pass after a true test (UM p. 3-30 reading).
  clamps       loop counts clamp to 1..3 and offsets to 0..5 for every recorded input (0, -1, 0x80000000, big).
  t3_dag7      recorded: I7 with bit 0 cleared, M7, L7, B7 at sync entry.
Usage: t3r3_model.py OBSERVED_TSV
"""
from __future__ import annotations

import sys

FAIL = []


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def clamp(v, lo, hi):
    return max(lo, min(hi, s32(v)))


def par(a, b, always=False):
    return [11 if a == b else (111 if always else 110)]


def modw(off, m, n, wrap=True):
    def step(i):
        i = i + s32(m)
        if wrap and n:
            if i >= n:
                i -= n
            elif i < 0:
                i += n
        return i
    i1 = step(off)
    return [i1 & 0xFFFFFFFF, step(i1) & 0xFFFFFFFF]


def cmov(a, b, off, always_post=False):
    o = clamp(off, 0, 5)
    buf = [100 + i for i in range(8)]
    eq = a == b
    r5 = buf[o] if eq else 77
    i_ld = o + (1 if eq or always_post else 0)
    if eq:
        buf[i_ld] = 55
    i_st = i_ld + (1 if eq or always_post else 0)
    return [r5, i_ld, i_st, buf[o], buf[o + 1], buf[o + 2]]


def lcnt(k):
    k = clamp(k, 1, 3)
    e2 = [k - p if p < k else 0 for p in range(3)]
    e1 = [(k - p - 1 if p < k - 1 else 0xFFFFFFFF) if p < k else 0 for p in range(3)]
    return e2 + e1 + [1, 0xFFFFFFFF, k, 1, 0xFFFFFFFF]


def dot(k, body, rule="before-e2"):
    """body: the loop instructions in order (last = e). Returns passes and final R1."""
    r1 = 1 << (clamp(k, 1, 3) - 1)
    az = False
    n = len(body)
    passes = 0
    extra = False
    while passes < 64:
        passes += 1
        seen = None
        for pos, op in enumerate(body):
            if pos == n - 3 and rule == "before-e2":
                seen = az
            if op == "pass":
                az = r1 == 0
            elif op == "shift":
                r1 >>= 1
            if pos == n - 3 and rule == "own-e2":
                seen = az
        if rule == "extra-pass":
            seen_now = az if n >= 3 else az
            if extra:
                break
            if seen_now:
                extra = True
            continue
        if seen:
            break
    return [passes, r1]


BODIES = {"t3_dot": ["pass", "modify", "shift"], "t3_dote1": ["shift", "pass", "modify"],
          "t3_dot4": ["pass", "modify", "shift", "nop"]}


def predict(m, ins, alt=None):
    if m == "t3_par":
        return par(*ins, always=alt == "always")
    if m == "t3_modw":
        return modw(*ins, wrap=alt != "nowrap")
    if m == "t3_cmov":
        return cmov(*ins, always_post=alt == "always")
    if m == "t3_lcnt":
        return lcnt(*ins)
    if m in BODIES:
        return dot(ins[0], BODIES[m], rule=alt or "before-e2")
    return None


ALTS = {"t3_par": ["always"], "t3_modw": ["nowrap"], "t3_cmov": ["always"],
        "t3_dot": ["own-e2", "extra-pass"], "t3_dote1": ["own-e2", "extra-pass"], "t3_dot4": ["own-e2", "extra-pass"]}
# A timing hypothesis for DO UNTIL must explain all three loop variants, so it is ruled out for the group.
GROUP = {"t3_dot": "dot", "t3_dote1": "dot", "t3_dot4": "dot"}


def main() -> int:
    rows = [l.split("\t") for l in open(sys.argv[1]).read().splitlines() if l and not l.startswith("#")]
    n, ruled = 0, {}
    for mod, tag, hv, ins, got, _ in rows:
        m = mod[:-4]
        inputs = [int(x, 16) for x in ins.split(",")]
        halves = [[int(g.split("/")[h], 16) for g in got.split(";")] for h in (0, 1)]
        if m == "t3_dag7":
            ok = halves[0] == halves[1] and halves[0][2] == 0
            print(f"{'ok  ' if ok else 'FAIL'} t3_dag7 {tag}: I7&~1 {halves[0][0]:08x} M7 {halves[0][1]:08x} "
                  f"L7 {halves[0][2]:08x} B7 {halves[0][3]:08x} (recorded)")
            if not ok:
                FAIL.append(tag)
            continue
        want = predict(m, inputs)
        if want is None:
            continue
        n += 1
        for h in (0, 1):
            if [w & 0xFFFFFFFF for w in want] != halves[h]:
                FAIL.append(f"{m} {tag} half {h}: card {halves[h]} rule {want}")
        for alt in ALTS.get(m, []):
            if [w & 0xFFFFFFFF for w in predict(m, inputs, alt)] != halves[0]:
                ruled.setdefault((GROUP.get(m, m), alt), []).append(f"{m}:{tag}")
    for f in FAIL:
        print("FAIL " + f)
    for m, alts in {GROUP.get(k, k): v for k, v in ALTS.items()}.items():
        for alt in alts:
            if (m, alt) not in ruled:
                FAIL.append(f"{m}: alternative '{alt}' is not ruled out by any row")
                print(f"FAIL {m}: alternative '{alt}' not ruled out")
            else:
                print(f"ruled out {m} '{alt}' by rows {', '.join(ruled[(m, alt)])}")
    print(f"integration.studio.t3r3.model: {n} form rows, {'FAIL' if FAIL else 'PASS'}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
