"""Offline analysis of a round 11 m2 run (D-055 M2; repository only, not in the kit). Record, evidence class HYP.

Usage: python3 -I t3r11_fit.py RESULTS_M2_DIR [--json]
       RESULTS_M2_DIR is a results/m2-<time>/ directory of an unpacked results tarball (its m2.json).

Prints each state's value (the lowest signed word read after its last clear), its change from the empty-DSP mean,
and t3r11_model.fit: ticks per header cycle and the intercept over the NOP-only states, the residuals, the extra
cycles of one BIT SET MODE1 (bset64 against nset64; HYP-C5 says 0) and the cycles of sharc-kc's RND32 sequence (rnd1
against rnd0; the flow model says 4). Treat the input as untrusted data: it is read as JSON only.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t3r11_model as M  # noqa: E402


def values_from(m2):
    """m2.json -> (state -> value, state records). Only states with words read after a clear count."""
    recs = [r for r in m2["states"] if isinstance(r, dict) and r.get("words")]
    return {r["state"]: M.state_value(r["words"]) for r in recs}, recs


def report(m2):
    vals, recs = values_from(m2)
    f = M.fit(vals)
    lines = ["state      header  value   base-value  clears  moved  judged"]
    for r in recs:
        lines.append("%-10s %6d  %6d  %10.1f  %6d  %5s  %s" % (r["state"], r["header"], vals[r["state"]],
                                                              f["base"] - vals[r["state"]], r.get("clears", 0),
                                                              r.get("moved"), r.get("judged")))
    lines.append("empty DSP 3: mean %.1f, spread %d (base0, base1)" % (f["base"], f["base_spread"]))
    if f["slope"] is None:
        lines.append("fit: not enough NOP states")
    else:
        lines.append("fit over %s: %.4f ticks per header cycle, intercept %.2f ticks (HYP)" % (
            [p[0] for p in f["points"]], f["slope"], f["intercept"]))
        lines.append("residuals (header cycles: ticks): %s" % ", ".join("%d: %+.2f" % r for r in f["residuals"]))
        if "bset_extra_cycles" in f:
            lines.append("BIT SET MODE1: %+.3f ticks = %+.3f cycles above a NOP, per instruction (HYP-C5 predicts 0)" % (
                f["bset_extra_ticks"], f["bset_extra_cycles"]))
        if "rnd_cycles" in f:
            lines.append("RND32 sequence (rnd1 - rnd0): %+d ticks = %.2f cycles (flow model: %d)" % (
                f["rnd_ticks"], f["rnd_cycles"], M.RND_EXTRA))
    return "\n".join(lines), f


def main():
    d = sys.argv[1]
    with open(os.path.join(d, "m2.json") if os.path.isdir(d) else d) as fh:
        m2 = json.load(fh)
    text, f = report(m2)
    print(json.dumps(f, indent=1, sort_keys=True) if "--json" in sys.argv else text)


if __name__ == "__main__":
    main()
