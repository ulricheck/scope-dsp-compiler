#!/usr/bin/env python3
"""A8 kernel rows under contract v0.11 MODE1 (lab.a8v11.v1) and the blind
studio T2 predictions (lab.a8v11.studio.v1).

Usage:
  python3 -I -B oracle/generate_a8v11.py                 # rows to stdout
  python3 -I -B oracle/generate_a8v11.py --check FILE    # compare FILE with the rows
  python3 -I -B oracle/generate_a8v11.py --studio        # studio predictions to stdout
  python3 -I -B oracle/generate_a8v11.py --studio --check FILE

Rows: the input vectors of the committed lab.a8kernels.v1 TSVs (oracle/a8),
lab.a8v9.v1 and lab.a8v10.v1 rows (oracle/a8v9, oracle/a8v10), each under
MODE1 = 0x00010000 (asserted equal to the source row), 0x00000000, and
carried bits; chains re-run with their own state; one unsupported_state
row per required-0 bit and kernel. No PRNG: the rows are a function of the
committed inputs. Schema: oracle/A8V11-SCHEMA.md.

Studio: the 136 input vectors of
integration/studio_kit/observed/t2-20261228-182048.tsv (columns 1, 2 and 4
only: module, tag, inputs in pad order; columns 5-7 are never read), mapped
to slots with experimental/llvm-sharc/abi/<kernel>.abi, predicted under
MODE1 = 0x00000000 (and, for information, 0x00010000).
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ORACLE = Path(__file__).resolve().parent
ROOT = ORACLE.parent
sys.path.insert(0, str(ORACLE))
import a8_exact as a8  # noqa: E402
import a8v9_exact as a9  # noqa: E402
import a8v10_exact as a10  # noqa: E402
import a8v11_exact as k11  # noqa: E402
import v11_exact as v11  # noqa: E402

SCHEMA, STUDIO_SCHEMA = "lab.a8v11.v1", "lab.a8v11.studio.v1"
ABI_DIR = ROOT / "experimental" / "llvm-sharc" / "abi"
T2 = ROOT / "integration" / "studio_kit" / "observed" / "t2-20261228-182048.tsv"
M32 = 0xFFFFFFFF
D, Z = 0x00010000, 0x00000000
CARRIED_EDGE = (0x00001800, 0x00011800)            # IRPTEN | NESTM, with RND32 = 0 and 1
CARRIED_ALL = (0xFFFE5FFC, 0xFFFF5FFC)             # every carried and reserved bit
REQUIRED = tuple(v11.REQUIRED_BITS.values())
ROW_KEYS = ("family", "kernel", "tag", "chain", "seq", "i7", "mode1", "inputs", "outcome", "error", "reject_pc",
            "out", "state")
A8_NAMES = tuple(a8.KERNELS)
A9_NAMES = tuple(a9.KERNELS)
A10_NAMES = tuple(a10.KERNELS)
STUDIO = ("gain_q31", "gain_f32", "attenuverter", "mixer2", "muladd", "clip_knee", "clip_knee_abs", "comp_knee",
          "decay_nest", "shaper2", "ms_width", "q31_pan", "iclamp", "quant", "bitcrush", "field12", "flagrot")


def h8(v):
    return f"{v & M32:08x}"


def read_abi(stem):
    slots = []
    for line in (ABI_DIR / f"{stem}.abi").read_text(encoding="utf-8").splitlines():
        f = line.split()
        if f and f[0] == "slot":
            if int(f[1]) != len(slots):
                raise ValueError(f"{stem}.abi: slot numbering")
            slots.append((f[2], f[3]))
    return slots


def abi_stem(kernel):
    return "clip_knee" if kernel == "clip_knee_abs" else kernel


# ------------------------------------------------------------------ a8 family (TSV rows, no chains)

def read_tsv(kernel):
    """-> list of (idx, tag, inputs dict, expected (outcome, out, state, error))."""
    lines = [ln for ln in (ORACLE / "a8" / f"{kernel}.tsv").read_text(encoding="utf-8").splitlines()
             if ln and not ln.startswith("#")]
    head = lines[0].split("\t")
    slots = read_abi(abi_stem(kernel))
    n_in = sum(1 for _, k in slots if k in ("sync_in", "param", "state"))
    ins, outs = head[3:3 + n_in], head[3 + n_in:-1]
    rows = []
    for ln in lines[1:]:
        f = ln.split("\t")
        vals = dict(zip(head, f))
        inputs = {k: vals[k] for k in ins}
        if vals["outcome"] == "rejected":
            exp = ("rejected", None, None, vals["error"])
        else:
            out = {k: vals[k] for k in outs if not k.endswith("'")}
            st = {k[:-1]: vals[k] for k in outs if k.endswith("'")}
            exp = (vals["outcome"], out, st, None if vals["error"] == "-" else vals["error"])
        rows.append((int(vals["idx"]), vals["tag"], inputs, exp))
    return rows


def a8_row(kernel, idx, tag, inputs, mode1):
    words = {k: int(v, 16) for k, v in inputs.items()}
    row = {"family": "a8", "kernel": kernel, "tag": tag, "chain": f"{kernel}.r{idx}", "seq": 0, "i7": idx % 2,
           "mode1": h8(mode1), "inputs": dict(inputs)}
    outcome, outs, error = k11.evaluate(kernel, words, mode1)
    if outcome == "rejected":
        pc = h8(k11.ENTRY) if error == v11.STATE else "any"
        row.update(outcome="rejected", error=error, reject_pc=pc, out=None, state=None)
        return row
    row.update(outcome=outcome, error=error, reject_pc="any" if outcome == "ok_or_rejected" else None,
               out={k: h8(v) for k, v in outs.items() if not k.endswith("'")},
               state={k[:-1]: h8(v) for k, v in outs.items() if k.endswith("'")})
    return row


def a8_expect(row):
    return (row["outcome"], row["out"], row["state"], row["error"])


# ------------------------------------------------------------------ a8v9 / a8v10 families (JSON rows, chains)

def enc(v):
    if isinstance(v, dict):
        return {"ptr": h8(v["ptr"]), "buf": [h8(x) for x in v["buf"]]}
    if isinstance(v, list):
        return [h8(x) for x in v]
    return h8(v)


def dec(v):
    if isinstance(v, dict):
        return {"ptr": int(v["ptr"], 16), "buf": [int(x, 16) for x in v["buf"]]}
    if isinstance(v, list):
        return [int(x, 16) for x in v]
    return int(v, 16)


def chains_of(path):
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    out = {}
    for r in rows:
        out.setdefault((r["kernel"], r["chain"]), []).append(r)
    return out


def chain_rows(family, src, mode1):
    """Re-run one source chain under mode1: sample seq + 1 takes the state
    computed here for sample seq; the chain ends at a rejected sample."""
    run = k11.run_v9 if family == "a8v9" else k11.run_v10
    states = (a9.KERNELS if family == "a8v9" else a10.KERNELS)[src[0]["kernel"]][2]
    out, prev = [], None
    for r in src:
        inputs = dict(r["inputs"])
        if prev is not None:
            inputs.update({s: prev[s] for s in states})
        row = {"family": family, "kernel": r["kernel"], "tag": r["tag"], "chain": r["chain"], "seq": r["seq"],
               "i7": r["i7"], "mode1": h8(mode1), "inputs": inputs}
        try:
            o, st = run(r["kernel"], {k: dec(v) for k, v in inputs.items()}, mode1)
        except v11.Rejected as e:
            pc = h8(e.pc) if getattr(e, "pc", None) is not None else "any"
            row.update(outcome="rejected", error=e.error, reject_pc=pc, out=None, state=None)
            out.append(row)
            break
        except (a9.Ambiguous, v11.Ambiguous):
            raise
        row.update(outcome="ok", error=None, reject_pc=None, out={k: h8(v) for k, v in o.items()},
                   state={k: enc(v) for k, v in st.items()})
        out.append(row)
        prev = row["state"]
    return out


SRC_KEYS = ("outcome", "error", "reject_pc", "out", "state")


def same(a, b):
    return all(a[k] == b[k] for k in SRC_KEYS)


# ------------------------------------------------------------------ rows

def required_rows(family, kernel, first_inputs, i7):
    rows = []
    for bit in REQUIRED:
        m = bit | D
        rows.append({"family": family, "kernel": kernel, "tag": "mode1:required0", "chain": f"{kernel}.m{bit:x}",
                     "seq": 0, "i7": i7, "mode1": h8(m), "inputs": first_inputs, "outcome": "rejected",
                     "error": v11.STATE, "reject_pc": h8(k11.ENTRY), "out": None, "state": None})
    return rows


def check_required(rows):
    """The model itself must reject at the entry (not just the fixed text above)."""
    for r in rows:
        if r["family"] == "a8":
            got = k11.evaluate(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()}, int(r["mode1"], 16))
            if got != ("rejected", None, v11.STATE):
                raise AssertionError(f"{r['kernel']}: MODE1 {r['mode1']} not rejected")
        else:
            run = k11.run_v9 if r["family"] == "a8v9" else k11.run_v10
            try:
                run(r["kernel"], {k: dec(v) for k, v in r["inputs"].items()}, int(r["mode1"], 16))
            except v11.Rejected as e:
                if (e.error, getattr(e, "pc", None)) != (v11.STATE, k11.ENTRY):
                    raise AssertionError(f"{r['kernel']}: MODE1 {r['mode1']}: {e.error}") from None
            else:
                raise AssertionError(f"{r['kernel']}: MODE1 {r['mode1']} not rejected")


# O11-1 ruling (DOMAIN_V11 section 3.2): FIX of |v| < 2^31 rounding to a magnitude
# of 2^31 is unsupported_number. Under RND32 = 0 these kernels reach it through a
# 40-bit product of exactly 2^31 - 1/2; under RND32 = 1 the product rounds to
# 2^31 and is out of the domain as before. (inputs, note)
O11_ROWS = {
    "q31_pan": (({"in": "00000000", "pan": "3fc00000", "aux": "55555555", "sh": "00000000"},
                 "outa: 0x55555555 * 1.5 = 2^31 - 1/2"),
                ({"in": "00000000", "pan": "3fc00000", "aux": "aaaaaaab", "sh": "00000000"},
                 "outa: -0x55555555 * 1.5 = -(2^31 - 1/2)")),
    "quant": (({"in": "477fff00", "steps": "47000080", "step": "3f800000", "knee": "00000000", "sh": "00000000"},
               "rcode: 65535 * 32768.5 = 2^31 - 1/2"),
              ({"in": "c77fff00", "steps": "47000080", "step": "3f800000", "knee": "00000000", "sh": "00000000"},
               "rcode: -65535 * 32768.5 = -(2^31 - 1/2)")),
}
STATS = {"ambiguous": []}


def gen_rows():
    rows = []
    STATS["ambiguous"] = []
    for kernel in A8_NAMES:
        src = read_tsv(kernel)
        krows = []
        for n, (idx, tag, inputs, exp) in enumerate(src):
            base = a8_row(kernel, idx, tag, inputs, D)
            if a8_expect(base) != exp:
                raise AssertionError(f"{kernel} row {idx}: MODE1 = 0x00010000 differs from lab.a8kernels.v1: "
                                     f"{a8_expect(base)} != {exp}")
            modes = [Z] + (list(CARRIED_EDGE) if tag.startswith("edge:") else []) + \
                (list(CARRIED_ALL) if n % 16 == 0 else [])
            krows.append(base)
            for m in modes:
                try:
                    r = a8_row(kernel, idx, tag, inputs, m)
                except v11.Ambiguous:
                    STATS["ambiguous"].append((kernel, idx, h8(m)))
                    continue
                krows.append(r)
        for j, (inputs, note) in enumerate(O11_ROWS.get(kernel, ())):
            for m in (D, Z):
                r = a8_row(kernel, j, "edge:o11_1", inputs, m)
                r["chain"] = f"{kernel}.o11_{j}"
                if (r["outcome"], r["error"]) != ("rejected", v11.NUMBER):
                    raise AssertionError(f"{kernel} O11-1 row {j} ({note}), MODE1 {h8(m)}: {r['outcome']}")
                krows.append(r)
        req = required_rows("a8", kernel, src[0][2], 0)
        check_required(req)
        rows += krows + req
    for family, path, names in (("a8v9", ORACLE / "a8v9" / "rows.json", A9_NAMES),
                                ("a8v10", ORACLE / "a8v10" / "rows.json", A10_NAMES)):
        chains = chains_of(path)
        for kernel in names:
            krows = []
            mine = [c for (k, _), c in chains.items() if k == kernel]
            for n, src in enumerate(mine):
                base = chain_rows(family, src, D)
                if len(base) != len(src) or not all(same(a, b) for a, b in zip(base, src)):
                    raise AssertionError(f"{family} {src[0]['chain']}: MODE1 = 0x00010000 differs from the source")
                if family == "a8v10" and not src[0]["tag"].startswith("edge:") and n % 4:
                    continue          # integer kernels: every 4th drawn chain (oracle.a8v11.rows checks all)
                modes = [Z] + (list(CARRIED_EDGE) if src[0]["tag"].startswith("edge:") else []) + \
                    (list(CARRIED_ALL) if n % 16 == 0 else [])
                krows += base
                for m in modes:
                    try:
                        krows += chain_rows(family, src, m)
                    except (a9.Ambiguous, v11.Ambiguous):
                        STATS["ambiguous"].append((kernel, src[0]["chain"], h8(m)))
            req = required_rows(family, kernel, mine[0][0]["inputs"], mine[0][0]["i7"])
            check_required(req)
            rows += krows + req
    return rows


def render(schema, rows, head=""):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"' + schema + '"' + head + ',"rows":[\n' + body + "]}\n"


# ------------------------------------------------------------------ studio T2 predictions

def read_t2():
    """Columns 1 (module), 2 (tag) and 4 (inputs, pad order) of each row. The
    other columns (source, want, got, ok) are split off unread."""
    out = []
    for ln in T2.read_text(encoding="utf-8").splitlines():
        if not ln or ln.startswith("#"):
            continue
        f = ln.split("\t", 4)                      # 0 module, 1 tag, 2 source, 3 inputs, [4] the rest (unused)
        out.append((f[0], f[1], f[3]))
    return out


def studio_row(idx, module, tag, words):
    if not (module.startswith("lab_") and module.endswith(".dsp")):
        raise ValueError(f"module name {module!r}")
    kernel = module[4:-4]
    if kernel not in STUDIO:
        raise ValueError(f"not a studio kernel: {kernel}")
    slots = read_abi(abi_stem(kernel))
    pads = [n for n, k in slots if k in ("sync_in", "param")]
    outs = [n for n, k in slots if k == "sync_out"]
    if any(k not in ("sync_in", "param", "sync_out") for _, k in slots):
        raise ValueError(f"{kernel}: state slot in a studio kernel")
    vals = words.split(",")
    if len(vals) != len(pads) or any(len(v) != 8 for v in vals):
        raise ValueError(f"row {idx}: {len(vals)} inputs for pads {pads}")
    inputs = dict(zip(pads, vals))
    row = {"idx": idx, "module": module, "tag": tag, "kernel": kernel, "inputs": inputs}
    res = {}
    for m in (Z, D):
        w = {k: int(v, 16) for k, v in inputs.items()}
        if kernel in A10_NAMES:
            try:
                o, _ = k11.run_v10(kernel, w, m)
                res[m] = ("ok", None, {k: h8(o[k]) for k in outs})
            except v11.Rejected as e:
                res[m] = ("rejected", e.error, None)
        else:
            outcome, o, error = k11.evaluate(kernel, w, m)
            res[m] = (outcome, error, None if o is None else {k: h8(o[k]) for k in outs})
    row.update(outcome=res[Z][0], error=res[Z][1], out=res[Z][2], out_rnd32_1=res[D][2],
               modes_differ=res[Z] != res[D])
    return row


def gen_studio():
    rows = [studio_row(i, *t) for i, t in enumerate(read_t2())]
    if len(rows) != 136:
        raise AssertionError(f"{len(rows)} studio rows, expected 136")
    sha = hashlib.sha256(T2.read_bytes()).hexdigest()
    head = (',"mode1":"00000000","source":"integration/studio_kit/observed/t2-20261228-182048.tsv"'
            f',"source_sha256":"{sha}","columns_read":[1,2,4]')
    return render(STUDIO_SCHEMA, rows, head)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--studio", action="store_true")
    p.add_argument("--check", type=Path)
    p.add_argument("--stats", action="store_true")
    a = p.parse_args(argv)
    text = gen_studio() if a.studio else render(SCHEMA, gen_rows())
    if a.stats:
        sys.stderr.write(f"ambiguous (not emitted): {STATS['ambiguous']}\n")
    if a.check:
        if a.check.read_text(encoding="utf-8") != text:
            sys.stderr.write(f"{a.check} differs from the generator output\n")
            return 1
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
