"""SHARC Lab T3 round 7 model (D-052): the expected output words of the judged modules, written from the C sources and
DOMAIN_V16, independent of lab::v16 and of sharc-kc.

- bitgate, trigmask: experimental/llvm-sharc/kernels/{bitgate,trigmask}.c, as steady-state outputs. The kit reads an
  output after the settle time, thousands of samples after the last pad change, so a kernel with private words is
  judged only on outputs that are the same for every start state once the pads are constant (build_kit.steady_rows
  checks that on lab::v16 from many start states). bitgate's outputs do not depend on its hold word. trigmask's do
  not once the trigger word has been constant for one sample: prev = trig, so rise = 0, hit = 0 and out = 0.
- t7_sz: integration/studio_kit/t3r7/t7_sz.s. sz after BTST x BY p is 1 iff p > 31 or bit p of x is 0 (DOMAIN_V16
  s.3, DOMAIN_V10 s.4); the kit judges only p = 0..31 and records the rest (R16-1 counts).
"""

F_ZERO, F_P5, F_M5, F_Q = 0x00000000, 0x40A00000, 0xC0A00000, 0x3E800000  # 0.0f, 5.0f, -5.0f, 0.25f


def sz(x, p):
    return p > 31 or not (x >> p) & 1


def steady(k, ins):
    """Output words, in _out<j> order, for constant pads `ins` (the module's pad order)."""
    if k == "bitgate":
        in0, in1, in2, in3, flags, invert = ins
        f = flags ^ invert
        a = in0 if f & 1 else F_ZERO
        b = in1 if f & 2 else F_ZERO
        c = in2 if f & (1 << 14) else F_ZERO
        d = in3 if f & (1 << 30) else F_ZERO
        if f & (1 << 8):
            a, d = d, a
        lamp = 10 if f & (1 << 20) else 0xFFFFFFFD
        return (a, b, c, d, lamp, 1 if f & (1 << 25) else 0)
    if k == "trigmask":
        trig, mask, mode, chan = ins
        c = chan & 31
        hit = 0  # rise = trig AND NOT prev = 0 once trig is constant; mode bit 2 (AND) and bit 3 (OR rise & 1) keep 0
        cv = F_P5 if mode & 1 else (F_M5 if mode & 2 else F_Q)
        armed = c if (mask >> c) & 1 else 0xFFFFFFFF
        return (10 if hit else 0, cv, hit, armed)
    if k == "t7_sz":
        x, p, a, b = ins
        s = sz(x, p)
        return (a if s else b, a if s else b, a if sz(x, 31) else b, b if not sz(x, 0) else a)
    raise KeyError(k)


def judged_count_ok(k, ins):
    """t7_sz rows are judged only for register counts 0..31 (D-052 scope: n >= 32 and negative counts are recorded)."""
    return k != "t7_sz" or ins[1] <= 31
