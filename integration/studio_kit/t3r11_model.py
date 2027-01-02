"""Round 11 (M2, D-055) plan facts and the offline analysis (used by build_kit.py and t3r11_fit.py; not in the kit).

The OS word _tcount (DSP 3 DM 0xC40D; fork docs/dsp_boot_analysis.md:553-560, :697) is, per the pin's notes and the
VCV developer, MIN(-TCOUNT0, _tcount) taken at the end of every sample's sync chain: minus the longest chain time since
it was last zero. That it measures the chain time, and in which unit, is HYP (D-055). M2 clears it (`poke`, fork
53ea7cdb) and reads it back with one module loaded at a time.

STATES: the m2 step's order. The module states run in descending header cycles, so that each state's word before its
clear holds the longer state before it: a clear that works must then move the word towards 0. A state counts as
judged (the word must move) only where the state before it has at least MOVE_MARGIN more header cycles; elsewhere (the
first baseline, the first module, equal or close neighbours) not moving is possible and is recorded. nset64 runs
before bset64, so that no judged state depends on HYP-C5 (the cost of BIT SET). HEADER: the
modules' header syncCycles by construction (t3r11_gen.py), which the builder checks against the module writer.
"""
HEADER = {"labnoop.dsp": 3, "r11_nop20.dsp": 20, "r11_nop100.dsp": 100, "r11_nop200.dsp": 200, "r11_nop400.dsp": 400,
          "r11_rnd0.dsp": 99, "r11_rnd1.dsp": 103, "r11_nset64.dsp": 134, "r11_bset64.dsp": 134}
STATES = [("base0", None), ("nop400", "r11_nop400.dsp"), ("nop200", "r11_nop200.dsp"), ("nset64", "r11_nset64.dsp"),
          ("bset64", "r11_bset64.dsp"), ("rnd1", "r11_rnd1.dsp"), ("nop100", "r11_nop100.dsp"),
          ("rnd0", "r11_rnd0.dsp"), ("nop20", "r11_nop20.dsp"), ("noop", "labnoop.dsp"), ("base1", None)]
MOVE_MARGIN = 50  # header cycles
# NOP-only code: the calibration fit. The empty DSP is the reference of every change, not a point of the line: a
# module's fixed cost (the chain's call and return around it) is the line's intercept.
NOP_SERIES = ("noop", "nop20", "rnd0", "nop100", "nop200", "nop400")
BSET_PAIRS = 64  # r11_bset64 - r11_nset64: 64 x (BIT SET - NOP)
RND_EXTRA = 4  # r11_rnd1 - r11_rnd0: save, BIT SET, restore, settling NOP


def header(state):
    m = dict(STATES)[state]
    return 0 if m is None else HEADER[m]


def judged_states():
    """States whose clear must move the word towards 0 (the state before has >= MOVE_MARGIN more header cycles)."""
    out = []
    for (prev, _), (s, _) in zip(STATES, STATES[1:]):
        if header(prev) - header(s) >= MOVE_MARGIN:
            out.append(s)
    return out


def signed32(w):
    w &= 0xFFFFFFFF
    return w - (1 << 32) if w & 0x80000000 else w


def state_value(words):
    """The state's value: the lowest signed word read after its last clear (the high-water mark over the reads)."""
    return min(signed32(w) for w in words)


def fit(values):
    """values: state -> signed value (state_value). Returns the analysis (record only, HYP):
    - base: the mean of the two empty-DSP values (base0, base1) and their spread;
    - ticks per header cycle and the intercept (a loaded module's fixed cost, in ticks), a least-squares line through
      (header cycles, base - value) over the NOP-only module states, with each state's residual;
    - bset: (nset64 - bset64) / 64 ticks, over the slope: the extra cycles of one BIT SET MODE1 (HYP-C5 says 0);
    - rnd: (rnd0 - rnd1) ticks over the slope: the cycles of sharc-kc's RND32 sequence (the flow model says 4)."""
    b = [values[s] for s in ("base0", "base1") if s in values]
    if not b:
        raise ValueError("no empty-DSP state")
    base = sum(b) / len(b)
    pts = [(header(s), base - values[s]) for s in NOP_SERIES if s in values]
    n = len(pts)
    mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    slope = sum((x - mx) * (y - my) for x, y in pts) / sxx if sxx else None
    icpt = my - slope * mx if slope is not None else None
    out = {"base": base, "base_spread": max(b) - min(b), "points": pts, "slope": slope, "intercept": icpt,
           "residuals": [(x, y - (icpt + slope * x)) for x, y in pts] if slope is not None else []}
    if slope:
        if "bset64" in values and "nset64" in values:
            t = (values["nset64"] - values["bset64"]) / BSET_PAIRS
            out["bset_extra_ticks"], out["bset_extra_cycles"] = t, t / slope
        if "rnd0" in values and "rnd1" in values:
            t = values["rnd0"] - values["rnd1"]
            out["rnd_ticks"], out["rnd_cycles"] = t, t / slope
    return out
