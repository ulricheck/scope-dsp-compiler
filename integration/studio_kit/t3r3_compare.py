#!/usr/bin/env python3
"""integration.studio.t3r3.flags (D-040): the T3 round 3 flag probes replayed on lab::v12.

For each recorded row of the flag modules (t3_shfl, t3_btfl, t3_fdfl, t3_fixfl, t3_alufl, t3_mffl), the
module's own compute instructions are assembled one by one (lab-asm, contract forms only) and executed in order
on lab::v12 (integration/v12probe `run`), starting from the row's inputs with every flag unknown. The probe-only
status stores (P1) are not executed; at each one the card's ASTAT (OBS, observed/t3r3-*.tsv, I7 = 0 half) is
compared with lab::v12 for the flags of the unit the preceding instruction drives (README_T3R3: other flags are
carry-over and masked). Register outputs are compared as values.

Per flag the outcome is one of: equal, DIFF (lab::v12 known and different: a contract defect), or unknown
(lab::v12 has the flag unknown, D-039; the card value is recorded as a v0.13 candidate). STKY words are not
compared: the card's STKY was already saturated by earlier rounds (s_in shows the bits set), so only bits that
appear for the first time are informative; they are listed.
Usage: t3r3_compare.py ROOT LAB_ASM V12PROBE OBSERVED_TSV [--list] [--contract 13|14|15|16] [--round t3r4|t3r5|t3r6]

--contract 16 (D-051): replay on lab::v16 (integration/v16probe). As 15, except that sz after a shifter op other
than BTST is unknown in lab::v16 by design (DOMAIN_V16 section 3, F1); those sz comparisons are counted as
"sz unknown (v0.16 F1)" and listed, not failed. --round t3r6 replays t6_ssfr, t6_ssfrv (SSFR regions in, (b), (c);
(a) stays outside the contract) and t6_btst of observed/t3r6-*.tsv. Only the flags of the unit the preceding
instruction drives are compared, so the inherited ALU/CACC bits of the stored ASTAT (0x0D00000D) are never read;
in t3r6 both I7 halves of every compared flag must agree.

--contract 15 (D-046): replay on lab::v15 (integration/v15probe). The written overflowing product (H1) now runs, so
t3_mffl prec_ovf is no longer an expected difference; round t3r4 adds t4_mvd and t4_mvw; --round t3r5 replays
t5_mvw and t5_mvx of observed/t3r5-*.tsv. In rounds t3r4/t3r5 no compared flag may stay unknown, and every
multiplier sticky bit lab::v15 knows to be 1 after a step must be set in the card's next STKY word.

--round t3r4 (D-043, with --contract 13): the round 4 shifter and zero-sum probes (t4_ashi, t4_shz, t4_zsum) of
observed/t3r4draft-*.tsv. Their modules are byte-identical in the draft kit the card ran and in the committed
sources. The only expected difference is t4_zsum big (a float add that overflows, outside the contract). Every sv
that lab::v13 has unknown (F2, F2i) must follow the register-form rule F1 (sv iff n > 0 and the shift overflows),
the v0.14 candidate; a row that does not fails the check.
"""
from __future__ import annotations

import collections
import re
import subprocess
import sys
from pathlib import Path

ROOT, LABASM, PROBE, OBS = sys.argv[1:5]
# --contract 13 (D-042): replay on lab::v13 (integration/v13probe). MM-002 is fixed and BTST is lifted there, so the only
# expected difference left is the written overflowing product of t3_mffl prec_ovf (still outside the contract).
# --contract 14 (D-044): replay on lab::v14 (integration/v14probe); same expectations as 13, and in round t3r4 no flag
# may stay unknown (G1/G2 make every recorded sv known).
CONTRACT = sys.argv[sys.argv.index("--contract") + 1] if "--contract" in sys.argv else "12"
V13 = CONTRACT in ("13", "14", "15", "16")
V15 = CONTRACT in ("15", "16")
V16 = CONTRACT == "16"
LAB = "lab::v" + CONTRACT
NAME = f"integration.studio.t3r3.flags_v{CONTRACT}" if V13 else "integration.studio.t3r3.flags"
# The differences the round 3 record shows (HARDWARE-VALIDATION.md, round 3). Any other difference fails.
EXPECTED = {
    # MM-002: ASHIFT SV. TR pp. B-65..B-68 say "set if shifted left by more than 0" (lab::v12 follows it); the card
    # sets SV for ASHIFT only on arithmetic overflow (OBS, 15 rows). LSHIFT follows the TR.
    "t3_shfl orsz a_ash: sv card 0 lab::v12 1", "t3_shfl x0 a_ash: sv card 0 lab::v12 1",
    "t3_shfl lost1 a_ash: sv card 0 lab::v12 1",
    # outside contract v0.12 (not lifted): BTST with p outside V10, a multifunction overflowing product
    "t3_btfl p128: lab::v12 does not run 'BTST R0 BY R1;'", "t3_btfl p100: lab::v12 does not run 'BTST R0 BY R1;'",
    "t3_btfl pm1: lab::v12 does not run 'BTST R0 BY R1;'", "t3_btfl pm32: lab::v12 does not run 'BTST R0 BY R1;'",
    "t3_mffl prec_ovf: lab::v12 does not run 'F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;'",
}
LIST = "--list" in sys.argv
if V13:
    EXPECTED = {f"t3_mffl prec_ovf: {LAB} does not run 'F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;'"}
if V15:
    EXPECTED = set()  # H1 (DOMAIN_V15 §1): the written overflowing product runs
MODULES = ("t3_shfl", "t3_btfl", "t3_fdfl", "t3_fixfl", "t3_alufl", "t3_mffl")
ROUND, MIN_FLAGS, MIN_VALUES = "t3r3", 1000, 150
if "--round" in sys.argv and sys.argv[sys.argv.index("--round") + 1] == "t3r4":
    if not V13:
        raise SystemExit("--round t3r4 needs --contract 13 or 14")
    ROUND, MIN_FLAGS, MIN_VALUES = "t3r4", 500, 90
    NAME = f"integration.studio.t3r4.flags_v{CONTRACT}"
    MODULES = ("t4_ashi", "t4_shz", "t4_zsum") + (("t4_mvd", "t4_mvw") if V15 else ())
    # the draft kit's 'big' row overflows (outside the contract); the corrected kit replaced it (big_cancel)
    EXPECTED = {f"t4_zsum big: {LAB} does not run 'F2 = F0 + F1;'"} \
        if "\nt4_zsum.dsp\tbig\t" in Path(OBS).read_text() else set()
if "--round" in sys.argv and sys.argv[sys.argv.index("--round") + 1] == "t3r5":
    if not V15:
        raise SystemExit("--round t3r5 needs --contract 15")
    ROUND, MIN_FLAGS, MIN_VALUES = "t3r5", 40, 13
    NAME = f"integration.studio.t3r5.flags_v{CONTRACT}"
    MODULES, EXPECTED = ("t5_mvw", "t5_mvx"), set()
if "--round" in sys.argv and sys.argv[sys.argv.index("--round") + 1] == "t3r6":
    if not V16:
        raise SystemExit("--round t3r6 needs --contract 16")
    ROUND, MIN_FLAGS, MIN_VALUES = "t3r6", 500, 40
    NAME = "integration.studio.t3r6.flags_v16"
    MODULES = ("t6_ssfr", "t6_ssfrv", "t6_btst")
    # region (a), x = y = -2^31, stays outside the contract (DOMAIN_V16 section 1)
    EXPECTED = {f"{m} a_minmin: lab::v16 does not run 'R2 = R0 * R1 (SSFR);'" for m in ("t6_ssfr", "t6_ssfrv")}
SHIFT_N = re.compile(r"(?:R\d+ = R\d+ OR |R\d+ = )ASHIFT R(\d+) BY (R(\d+)|-?\d+);")


def f1_sv(x: int, n: int) -> int:
    """F1 (DOMAIN_V13): sv iff n > 0 and the signed result does not fit in 32 bits (for n >= 32 iff x != 0)."""
    sx = x - (1 << 32) if x >> 31 else x
    return int(n > 0 and not -(1 << 31) <= sx * (1 << min(n, 64)) < (1 << 31))
LAB_BITS = ["az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
            "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis", "sv", "sz", "ss"]   # DOMAIN_V10 §5 order
ASTAT = {"az": 0, "av": 1, "an": 2, "ac": 3, "as": 4, "ai": 5, "mn": 6, "mv": 7, "mu": 8, "mi": 9, "af": 10,
         "sv": 11, "sz": 12, "ss": 13}                                                 # TR Table E-? / p. E-8
STKY = {0: "aus", 1: "avs", 2: "aos", 5: "ais", 6: "mos", 7: "mvs", 8: "mus", 9: "mis"}
ALU, MUL, SHF = ("az", "av", "an", "ac", "as", "ai", "af"), ("mn", "mv", "mu", "mi"), ("sv", "sz", "ss")
SHIFT_OPS = re.compile(r"\b(LSHIFT|ASHIFT|ROT|FDEP|FEXT|BSET|BCLR|BTGL|BTST)\b")


def units(text: str) -> tuple:
    if SHIFT_OPS.search(text):
        return SHF
    parts = text.rstrip(";").split(",")
    u = ()
    for p in parts:
        u += MUL if "*" in p else ALU
    return tuple(dict.fromkeys(u))


def word(text: str) -> str:
    r = subprocess.run([LABASM, "--format", "words", "-"], input=text + "\n", capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"lab-asm rejects a contract line of a flag probe: {text!r}: {r.stderr.strip()}")
    return r.stdout.split()[0]


def program(module: str):
    """(steps, input_regs): steps are ('op', text, word) / ('astat', out) / ('stky', out) / ('reg', out, reg)."""
    src = (Path(ROOT) / "integration/studio_kit" / ROUND / f"{module}.s").read_text()
    body = src.split(f"{module}_sync:", 1)[1].split(".ENDSEG", 1)[0]
    steps, inregs = [], {}
    for raw in body.splitlines():
        t = re.sub(r"/\*.*?\*/", "", raw).strip()
        if not t or t.endswith(":") or t.startswith("JUMP") or t == "NOP;":
            continue
        m = re.fullmatch(r"R(\d+) = DM\(input(\d+), I7\);", t)
        if m:
            inregs[int(m.group(1))] = int(m.group(2))
            continue
        if re.fullmatch(r"DM\(_out\d+, I7\) = (IRPTL|IMASK|IMASKP|MODE1);", t):
            continue  # interrupt registers and MODE1: recorded only (README_T3R5), not part of the Machine
        m = re.fullmatch(r"DM\(_out(\d+), I7\) = (ASTAT|STKY|R(\d+));", t)
        if m:
            steps.append(("astat", int(m.group(1))) if m.group(2) == "ASTAT" else
                         ("stky", int(m.group(1))) if m.group(2) == "STKY" else
                         ("reg", int(m.group(1)), int(m.group(3))))
            continue
        steps.append(("op", t, word(t)))
    return steps, inregs


class V12:
    def __init__(self):
        self.p = subprocess.Popen([PROBE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def run(self, w: str, regs: dict, st: int, unk: int):
        line = f"run pm:9000={w} pc=9000 stop=9001 max=4 st={st:06x} UNK={unk:06x} " + \
               " ".join(f"{k}={v:x}" for k, v in regs.items())
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        out = self.p.stdout.readline().split()
        if out[:2] != ["S", "ok"]:
            self.last = " ".join(out[:2])
            return None
        kv = dict(t.split("=", 1) for t in out[10:] if "=" in t)
        kv.update(dict(t.split("=", 1) for t in out if t.startswith(("st=", "UNK="))))
        # R<k> and the 40-bit extension bytes X<k> (DOMAIN_V11 §5) are both carried to the next step
        regs = {k: int(v, 16) for k, v in kv.items() if re.fullmatch(r"[RX]\d+", k)}
        return regs, int(kv["st"], 16), int(kv.get("UNK", "0"), 16)


def main() -> int:
    abi = {}
    for m in MODULES:
        abi[m] = [l.split()[2] for l in (Path(ROOT) / "integration/studio_kit" / ROUND / f"{m}.abi").read_text().splitlines()
                  if l.startswith("slot") and " sync_out " in l]
    progs = {m: program(m) for m in MODULES}
    v = V12()
    tally, diffs, unknown, firsts, valdiff = collections.Counter(), [], collections.Counter(), [], []
    prev_stky = None
    unk_rows = []
    for line in Path(OBS).read_text().splitlines():
        if line.startswith("#"):
            continue
        mod, tag, hv, ins, got, _ = line.split("\t")
        m = mod[:-4]
        if m not in MODULES:
            continue
        card = [int(g.split("/")[0], 16) for g in got.split(";")]
        card1 = [int(g.split("/")[1], 16) for g in got.split(";")]
        inputs = [int(x, 16) for x in ins.split(",")]
        steps, inregs = progs[m]
        regs = {f"R{r}": inputs[i] for r, i in inregs.items()}
        st, unk = 0, (1 << len(LAB_BITS)) - 1
        last_units, ok, last_n, last_btst = (), True, None, False
        for s in steps:
            if s[0] == "op":
                mm = SHIFT_N.fullmatch(s[1])
                last_n = None if not mm else (regs.get(f"R{mm.group(1)}"),
                                              int(mm.group(2)) if mm.group(3) is None else regs.get(f"R{mm.group(3)}"))
                res = v.run(s[2], regs, st, unk)
                if res is None:
                    tally[f"{LAB} does not run the step"] += 1
                    diffs.append(f"{m} {tag}: {LAB} does not run {s[1]!r}")
                    ok = False
                    break
                regs, st, unk = res
                last_units = units(s[1])
                last_btst = "BTST" in s[1]
            elif s[0] == "astat" and last_units:
                c = card[s[1]]
                for f in last_units:
                    b = LAB_BITS.index(f)
                    cv = c >> ASTAT[f] & 1
                    if ROUND == "t3r6" and card1[s[1]] >> ASTAT[f] & 1 != cv:
                        diffs.append(f"{m} {tag} {abi[m][s[1]]}: {f} differs between the I7 halves")
                    if V16 and f == "sz" and unk >> b & 1 and not last_btst:
                        tally["sz unknown (v0.16 F1)"] += 1
                        unk_rows.append(f"{m} {tag} {abi[m][s[1]]}: sz={cv} (v0.16 F1)")
                        continue
                    if unk >> b & 1:
                        unknown[f"{f}={cv}"] += 1
                        unk_rows.append(f"{m} {tag} {abi[m][s[1]]}: {f}={cv}")
                        tally[f"flag unknown in {LAB}"] += 1
                        if ROUND == "t3r4":
                            n = last_n and last_n[1]
                            if f == "sv" and last_n and None not in last_n:
                                n = n - (1 << 32) if n >> 31 else n
                                if f1_sv(last_n[0], n) == cv:
                                    tally["unknown sv follows F1"] += 1
                                else:
                                    diffs.append(f"{m} {tag} {abi[m][s[1]]}: sv card {cv} F1 {f1_sv(last_n[0], n)}")
                            else:
                                diffs.append(f"{m} {tag} {abi[m][s[1]]}: {f} unknown outside the F1 check")
                    elif (st >> b & 1) == cv:
                        tally["flag equal"] += 1
                    else:
                        tally["flag DIFF"] += 1
                        diffs.append(f"{m} {tag} {abi[m][s[1]]}: {f} card {cv} {LAB} {st >> b & 1}")
            elif s[0] == "reg":
                if regs.get(f"R{s[2]}") is None or not ok:
                    continue
                if regs[f"R{s[2]}"] == card[s[1]]:
                    tally["value equal"] += 1
                else:
                    tally["value DIFF"] += 1
                    valdiff.append(f"{m} {tag} {abi[m][s[1]]}: card {card[s[1]]:08x} {LAB} {regs['R' + str(s[2])]:08x}")
            elif s[0] == "stky":
                c = card[s[1]]
                if V15 and ok and last_units:
                    for b, n in STKY.items():
                        k = LAB_BITS.index(n)
                        if n in ("mos", "mvs", "mus", "mis") and not unk >> k & 1 and st >> k & 1:
                            if c >> b & 1:
                                tally["sticky 1 equal"] += 1
                            else:
                                tally["flag DIFF"] += 1
                                diffs.append(f"{m} {tag} {abi[m][s[1]]}: {n} card 0 {LAB} 1")
                if prev_stky is not None:
                    new = [n for b, n in STKY.items() if c >> b & 1 and not prev_stky >> b & 1]
                    if new:
                        firsts.append(f"{m} {tag} {abi[m][s[1]]}: first appearance of {','.join(new)}")
                prev_stky = c
    for d in diffs:
        print("DIFF " + d)
    for d in valdiff:
        print("VALUE DIFF " + d)
    for f in firsts:
        print("STKY " + f)
    if LIST:
        for u in unk_rows:
            print("UNKNOWN " + u)
        print(f"unknown in {LAB}, card values: " + ", ".join(f"{k} x{n}" for k, n in sorted(unknown.items())))
    print(f"{NAME}: " + ", ".join(f"{k} {n}" for k, n in sorted(tally.items())))
    got = set(diffs) | set(valdiff)
    if got != EXPECTED or len(diffs) + len(valdiff) != len(got):
        for d in sorted(got - EXPECTED):
            print("UNEXPECTED " + d)
        for d in sorted(EXPECTED - got):
            print("MISSING " + d)
        print(f"{NAME}: FAIL")
        return 1
    if ROUND in ("t3r4", "t3r5", "t3r6") and CONTRACT in ("14", "15", "16") and tally[f"flag unknown in {LAB}"]:
        print(f"{NAME}: FAIL ({tally[f'flag unknown in {LAB}']} flags still unknown in {LAB})")
        return 1
    if tally["flag equal"] < MIN_FLAGS or tally["value equal"] < MIN_VALUES:
        print(f"{NAME}: FAIL (too few comparisons)")
        return 1
    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
