"""Helpers for the oracle.a8v11.* tests."""
import json

from common_v2 import ORACLE, ROOT  # noqa: F401  (sets sys.path)
import a8v11_second as s2

ROWS = ORACLE / "a8v11" / "rows.json"
STUDIO = ORACLE / "a8v11" / "studio_t2_predicted.json"
T2 = ROOT / "integration" / "studio_kit" / "observed" / "t2-20261228-182048.tsv"
D, Z = 0x00010000, 0x00000000
SHA = "7139cf80bdb9f20b74e9744bb28c29f345f3f83fd9cec31aa2e795d434a20a30"
STUDIO_SHA = "590fd70dc999dea28d5afe29fa8a5f21d104bbbaedbe1440220b346be20bd742"
OUT_KEYS = ("outcome", "error", "reject_pc", "out", "state")


def committed():
    return json.loads(ROWS.read_text(encoding="utf-8"))["rows"]


def studio():
    return json.loads(STUDIO.read_text(encoding="utf-8"))


def expect(r):
    return tuple(json.dumps(r[k], sort_keys=True) for k in OUT_KEYS)


def second(r):
    """The second method's view of one row, in the committed row's terms."""
    m = int(r["mode1"], 16)
    if r["family"] == "a8":
        o, outs, e = s2.a8_outcome(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()}, m)
        if o == "rejected":
            got = dict(outcome=o, error=e, reject_pc="00009000" if e == "unsupported_state" else "any",
                       out=None, state=None)
        else:
            got = dict(outcome=o, error=e, reject_pc="any" if o == "ok_or_rejected" else None,
                       out={k: "%08x" % v for k, v in outs.items() if not k.endswith("'")},
                       state={k[:-1]: "%08x" % v for k, v in outs.items() if k.endswith("'")})
    else:
        fn = s2.v9_outcome if r["family"] == "a8v9" else s2.v10_outcome
        res = fn(r["kernel"], r["inputs"], m)
        if res[0] == "ok":
            got = dict(outcome="ok", error=None, reject_pc=None, out=res[1], state=res[2])
        else:
            got = dict(outcome=res[0], error=res[1], reject_pc=res[2], out=None, state=None)
    return expect(got)


def model(g, rows):
    """The generator's model (g.k11) re-run on committed rows: a8 rows one by
    one, chains as committed (inputs already carry the state)."""
    out, i = [], 0
    while i < len(rows):
        r = rows[i]
        if r["family"] == "a8":
            out.append(expect(g.a8_row(r["kernel"], 0, r["tag"], r["inputs"], int(r["mode1"], 16))))
            i += 1
            continue
        j = i
        while j < len(rows) and (rows[j]["family"], rows[j]["chain"], rows[j]["mode1"]) == \
                (r["family"], r["chain"], r["mode1"]) and rows[j]["seq"] == rows[i]["seq"] + (j - i):
            j += 1
        try:
            got = g.chain_rows(r["family"], rows[i:j], int(r["mode1"], 16))
        except g.v11.Rejected as e:
            got = [dict(outcome="rejected", error=e.error, reject_pc="?", out=None, state=None)]
        got += [dict(outcome="missing", error=None, reject_pc=None, out=None, state=None)] * (j - i - len(got))
        out += [expect(x) for x in got[:j - i]]
        i = j
    return out


def studio_second(r, mode1):
    """The second method's outputs for one studio row under mode1."""
    if r["kernel"] in ("bitcrush", "field12", "flagrot"):
        res = s2.v10_outcome(r["kernel"], r["inputs"], mode1)
        return (res[0], None if res[0] == "ok" else res[1], res[1] if res[0] == "ok" else None)
    o, outs, e = s2.a8_outcome(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()}, mode1)
    return (o, e, None if outs is None else {k: "%08x" % outs[k] for k in r["out"]})


def studio_model(g, r):
    m = g.studio_row(r["idx"], r["module"], r["tag"], ",".join(r["inputs"].values()))
    return (m["outcome"], m["error"], m["out"], m["out_rnd32_1"])
