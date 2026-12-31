#!/usr/bin/env python3
"""SHARC Lab T3 round 7 (D-052) xdsp step: check the conclusions drawn from the observed table (OBS).

Reads integration/studio_kit/observed/t3r7-xdsp-*.tsv (untrusted data: key<TAB>value lines, parsed as numbers and fixed
header text only). The table keeps the per-sample histograms the lab derived from the run's trace: forward = DSP 3
counter - DSP 4 copy, round_trip = DSP 3 counter - DSP 4 copy read back on DSP 3. Slot blocks follow the f13e583
model: block base 0xC080 + 0x40 * dsp, slot k at base + 4 + 2k, k < 28 (module/SYNC-SLOTS.md "Pin f13e583").
Exit 0 if every fact holds, 1 otherwise.

  t3r7_xdsp_facts.py OBSERVED_TSV               check the facts
  t3r7_xdsp_facts.py OBSERVED_TSV --mutations   also check that each deliberate edit of the table fails a fact
"""
import sys
from pathlib import Path

N_SLOTS = 28


def block(dsp):
    lo = 0xC080 + 0x40 * dsp + 4
    return lo, lo + 2 * N_SLOTS


def parse(lines):
    kv = {}
    for line in lines:
        if line.startswith("#") or not line.strip():
            continue
        k, v = line.rstrip("\n").split("\t", 1)
        if k in kv:
            raise SystemExit("duplicate key " + k)
        kv[k] = v
    return kv


def hist(v):
    return {int(a): int(b) for a, b in (p.split(":") for p in v.split(","))} if v else {}


def facts(lines, quiet=False):
    kv = parse(lines)
    fails = []

    def check(name, ok):
        if not quiet:
            print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)

    def get(k, conv=str):
        try:
            return conv(kv[k])
        except (KeyError, ValueError):
            return None

    def cyc(k):
        v = get(k)
        try:
            a, b = (int(x) for x in v.split("->"))
            return b - a
        except (AttributeError, ValueError):
            return None

    check("cycles: DSP 3 +10 (t7_cnt) and DSP 4 +6 (t7_rd) after the loads",
          cyc("cycles_dsp3") == 10 and cyc("cycles_dsp4") == 6)

    def slots_ok(k, dsp):
        v = get(k)
        s = [int(x, 16) for x in v.split(",")] if v else []
        lo, hi = block(dsp)
        return len(s) == 2 and len(set(s)) == len(s) and all(lo <= x < hi and (x - lo) % 2 == 0 for x in s)

    check("DSP 3 output slots: 2 distinct even slots inside [0xC144, 0xC17C)", slots_ok("slots_dsp3", 3))
    check("DSP 4 output slots: 2 distinct even slots inside [0xC184, 0xC1BC)", slots_ok("slots_dsp4", 4))
    check("DSP 3 sync block read at 0xC140, 64 words", get("block_dsp3") == "c140/64"
          and len((get("block_dsp3_words") or "").split(",")) == 64)

    c = get("const_set")
    n = get("trace_samples", int)
    check("constant: the set value is in DSP 3's slot and DSP 4's output, both halves, and every traced sample",
          c is not None and get("const_dsp3_slot") == c + "/" + c and get("const_dsp4_out") == c + "/" + c
          and get("trace_ch1_values") == c and hist(get("trace_ch1_deltas")) == {0: n - 1})
    check("counter: +1 per traced sample on DSP 3 (ch2), on DSP 4's copy (ch0) and on the copy read back (ch3)",
          n is not None and n > 1000 and all(hist(get(f"trace_ch{i}_deltas")) == {1: n - 1} for i in (0, 2, 3)))
    fw, rt = hist(get("forward_hist")), hist(get("round_trip_hist"))
    check("forward lag one constant 2 samples, in every traced sample (trace-relative, HYP same capture phase)",
          fw == {2: n})
    check("round trip one constant 4 samples (both on DSP 3) = 2 x the forward lag",
          rt == {4: n} and len(fw) == 1 and list(rt)[0] == 2 * list(fw)[0])
    check("the kit's own verdicts agree: forward 2/one, round trip 4/one",
          get("kit_forward") == "2/one" and get("kit_round_trip") == "4/one")
    d = get("driver") or ""
    check("driver: the pulsard behind /run/pulsard.sock on board pulsar2 runs pin f13e583, 8 pinned files equal, set fix",
          "behind /run/pulsard.sock, board pulsar2" in d and "pin f13e583, 8 pinned files equal, differ none, missing none" in d
          and "both_op,set_both" in d)
    return fails


def edit(key, fn):
    return (lambda l: l.startswith(key + "\t"), lambda l: key + "\t" + fn(l.rstrip("\n").split("\t", 1)[1]) + "\n")


MUTATIONS = {
    "DSP 3 cycles +11": edit("cycles_dsp3", lambda v: "0->11"),
    "DSP 4 cycles +5": edit("cycles_dsp4", lambda v: "0->5"),
    "DSP 3 slots equal": edit("slots_dsp3", lambda v: v.split(",")[0] + "," + v.split(",")[0]),
    "DSP 3 slot odd": edit("slots_dsp3", lambda v: "c145," + v.split(",")[1]),
    "DSP 3 slot past the block": edit("slots_dsp3", lambda v: "c17c," + v.split(",")[1]),
    "DSP 4 slot in DSP 3's block": edit("slots_dsp4", lambda v: "c144," + v.split(",")[1]),
    "constant: one half of DSP 4's output differs": edit("const_dsp4_out", lambda v: v.split("/")[0] + "/00000000"),
    "constant: a second value in the trace": edit("trace_ch1_values", lambda v: "00000000," + v),
    "counter: a step of 2 on DSP 4's copy": edit("trace_ch0_deltas", lambda v: "1:%d,2:1" % (int(v.split(":")[1]) - 1)),
    "forward lag alternates 2/3": edit("forward_hist", lambda v: "2:%d,3:1" % (int(v.split(":")[1]) - 1)),
    "round trip 5": edit("round_trip_hist", lambda v: "5:" + v.split(":")[1]),
    "driver: a pinned file differs": edit("driver", lambda v: v.replace("differ none", "differ pulsard.py")),
}


def main():
    lines = Path(sys.argv[1]).read_text(encoding="ascii").splitlines(keepends=True)
    fails = facts(lines)
    if "--mutations" in sys.argv[2:]:
        for name, (pred, fn) in MUTATIONS.items():
            out, done = [], False
            for line in lines:
                if not done and pred(line):
                    line, done = fn(line), True
                out.append(line)
            got = facts(out, quiet=True) if done else []
            print(("ok   " if got else "FAIL ") + f"mutation '{name}' fails {len(got)} fact(s)")
            if not got:
                fails.append("mutation " + name)
    if fails:
        print(f"{len(fails)} facts do not hold")
        return 1
    print("all facts hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
