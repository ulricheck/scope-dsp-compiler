#!/usr/bin/env python3
"""SHARC Lab T3 round 7 (D-052): check the conclusions drawn from the observed table (OBS).

Reads integration/studio_kit/observed/t3r7-*.tsv (untrusted data: parsed as hex words and fixed header fields only) and
asserts each fact that HARDWARE-VALIDATION.md "T3 round 7" states.
- bitgate and trigmask: the card words are checked against t3r7_model.steady, which is written from the C sources.
- t7_sz: the card words are checked against the t7_sz.s semantics, computed here from the inputs:
  - out0 = out1 = (sz ? a : b), with sz after BTST x BY Rp = (p > 31 or bit p of x clear), DOMAIN_V16 s.3;
  - out2 = (bit 31 of x clear ? a : b);
  - out3 = (bit 0 of x set ? b : a).
Exit 0 if every fact holds, 1 otherwise.

  t3r7_facts.py OBSERVED_TSV               check the facts
  t3r7_facts.py OBSERVED_TSV --mutations   also check that each deliberate edit of the table fails a fact
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t3r7_model  # noqa: E402

SLOT_LO, SLOT_N = 0xC144, 28          # f13e583: DSP 3 block 0xC140, slot k at base + 4 + 2k, k < 28 (module/SYNC-SLOTS.md)
RECORDED = ("f_p32", "f_p63", "f_p127", "f_p128", "f_m1", "f_m128", "g_p32")


def s32(v):
    return v - (1 << 32) if v >> 31 else v


def parse(lines):
    rows, slots, tear, driver = {}, {}, None, ""
    for line in lines:
        if line.startswith("# slots "):
            _, _, m, s = line.split()
            slots[m.removesuffix(".dsp")] = [int(x, 16) for x in s.split(",")]
        elif line.startswith("# tear "):
            tear = dict(kv.split("=", 1) for kv in line.split()[3:])
        elif line.startswith("# driver: "):
            driver = line
        elif line.startswith("#") or not line.strip():
            continue
        else:
            f = line.rstrip("\n").split("\t")
            outs = [tuple(int(h, 16) for h in o.split("/")) for o in f[4].split(";")]
            if any(len(o) != 2 for o in outs):
                raise SystemExit("bad row: %s %s" % (f[0], f[1]))
            rows[(f[0].removesuffix(".dsp"), f[1])] = ([int(h, 16) for h in f[3].split(",")], outs, f[5])
    return rows, slots, tear, driver


def sz_words(ins):
    x, p, a, b = ins
    sz = s32(p) > 31 or s32(p) < 0 or not (x >> s32(p)) & 1   # negative counts: SZ = 1 on the card (round 6 HV-bitneg)
    return [a if sz else b, a if sz else b, b if x >> 31 else a, b if x & 1 else a]


def facts(lines, quiet=False):
    rows, slots, tear, driver = parse(lines)
    fails = []

    def check(name, ok):
        if not quiet:
            print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)

    def both(outs, want):
        return len(outs) == len(want) and all(o == (w, w) for o, w in zip(outs, want))

    for k, n in (("bitgate", 13), ("trigmask", 8)):
        r = [(t, v) for (m, t), v in rows.items() if m == k]
        check(f"{k}: {n} judged rows, all equal on the card and equal to the C-source steady state in both halves",
              len(r) == n and all(j == "1" and both(o, t3r7_model.steady(k, i)) for _, (i, o, j) in r))
    sz = {t: v for (m, t), v in rows.items() if m == "t7_sz"}
    judged = {t: v for t, v in sz.items() if v[2] != "-"}
    check("t7_sz: 12 judged rows (counts 0..31), all equal, and equal to BTST x BY Rp in both halves",
          len(judged) == 12 and all(j == "1" and 0 <= i[1] <= 31 and both(o, sz_words(i)) for i, o, j in judged.values()))
    rec = {t: v for t, v in sz.items() if v[2] == "-"}
    check("t7_sz: 7 recorded rows (counts 32, 63, 127, 128, -1, -128) take the SZ = 1 branch (out0 = out1 = a) in both "
          "halves; out2, out3 as for x",
          sorted(rec) == sorted(RECORDED) and all(both(o, sz_words(i)) and o[0] == (i[2], i[2]) for i, o, _ in rec.values()))
    fix = [v for (m, _), v in rows.items() if m == "t3_fix"]
    check("t3_fix: 2 judged rows, all equal", len(fix) == 2 and all(j == "1" for _, _, j in fix))
    check("42 rows in total: 35 judged equal, 7 recorded",
          len(rows) == 42 and sum(v[2] == "1" for v in rows.values()) == 35 and sum(v[2] == "-" for v in rows.values()) == 7)
    check("set tear: 32 sets reached t7_tear as 32 changes, excess 0, counter 1 -> 0x21 in both halves",
          tear is not None and tear.get("sets") == "32" and tear.get("changes") == "32" and tear.get("excess") == "0"
          and tear.get("c0") == "00000001/00000001" and tear.get("c1") == "00000021/00000021")
    allslots = [s for v in slots.values() for s in v]
    check("slots: every output of the 4 T3 modules in DSP 3's f13e583 block (0xC144 + 2k, k < 28), distinct per module",
          sorted(slots) == ["bitgate", "t3_fix", "t7_sz", "trigmask"]
          and all(SLOT_LO <= s < SLOT_LO + 2 * SLOT_N and (s - SLOT_LO) % 2 == 0 for s in allslots)
          and all(len(set(v)) == len(v) for v in slots.values()))
    check("driver: the pulsard behind /run/pulsard.sock on board pulsar2 runs pin f13e583, 8 pinned files equal, none "
          "differ or missing, set fix present",
          "behind /run/pulsard.sock, board pulsar2" in driver and "pin f13e583, 8 pinned files equal, differ none, missing none"
          in driver and "both_op,set_both" in driver)
    return fails


def mutate(lines, pred, fn):
    out, done = [], False
    for line in lines:
        if not done and pred(line):
            line, done = fn(line), True
        out.append(line)
    if not done:
        raise SystemExit("mutation found no line to edit")
    return out


def set_field(line, i, v):
    f = line.rstrip("\n").split("\t")
    f[i] = v
    return "\t".join(f) + "\n"


def flip_half(line, k):
    f = line.rstrip("\n").split("\t")
    outs = f[4].split(";")
    a, b = outs[k].split("/")
    outs[k] = a + "/" + "%08x" % (int(b, 16) ^ 1)
    f[4] = ";".join(outs)
    return "\t".join(f) + "\n"


MUTATIONS = {
    "bitgate b0: one output half flipped": (lambda l: l.startswith("bitgate.dsp\tb0\t"), lambda l: flip_half(l, 0)),
    "trigmask t3: judged 0": (lambda l: l.startswith("trigmask.dsp\tt3\t"), lambda l: set_field(l, 5, "0")),
    "t7_sz f_p32: out0 = b (SZ = 0 branch)": (lambda l: l.startswith("t7_sz.dsp\tf_p32\t"),
                                             lambda l: set_field(l, 4, "a5a50002/a5a50002;" + l.split("\t")[4].split(";", 1)[1])),
    "t7_sz m_p31: out3 half flipped": (lambda l: l.startswith("t7_sz.dsp\tm_p31\t"), lambda l: flip_half(l, 3)),
    "tear: excess 2": (lambda l: l.startswith("# tear "), lambda l: l.replace("excess=0", "excess=2")),
    "slots: a trigmask slot outside the block": (lambda l: l.startswith("# slots trigmask"),
                                                 lambda l: l.rsplit(" ", 1)[0] + " c17c," + l.rsplit(" ", 1)[1].split(",", 1)[1]),
    "driver: one pinned file differs": (lambda l: l.startswith("# driver: "),
                                        lambda l: l.replace("differ none", "differ pulsar_loader.py")),
    "t3_fix: one row dropped": (lambda l: l.startswith("t3_fix.dsp\tc_max\t"), lambda l: ""),
}


def main():
    lines = Path(sys.argv[1]).read_text(encoding="ascii").splitlines(keepends=True)
    fails = facts(lines)
    if "--mutations" in sys.argv[2:]:
        for name, (pred, fn) in MUTATIONS.items():
            got = facts(mutate(lines, pred, fn), quiet=True)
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
