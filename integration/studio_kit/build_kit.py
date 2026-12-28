"""Build the SHARC Lab studio kit (D-032: T0, T1, T2 on DSP 3).

Usage: build_kit.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS OUT_DIR

OUT_DIR/sharc-lab-studio-kit/ gets:
  modules/labnoop.dsp           (pinned 62fa5159…, the TRIAL-NOOP file)
  modules/lab_<k>.dsp           the T2 kernel modules (lab-asm obj -> module writer)
  expected.json                 per module: sha256, pads, syncCycles, heap words, exit sites;
                                per T2 kernel: rows of input pad values -> expected output words
  studio_kit.py, README.md, SHA256SUMS
and OUT_DIR/sharc-lab-studio-kit.tar.gz (deterministic member order and mtimes).

T2 rows: independent oracle rows where they exist (oracle/a8/<k>.tsv lab.a8kernels.v1, oracle/a8v10
lab.a8v10.v1; outcome ok only), otherwise lab::v10 predictions of the absolute image (labelled
"lab-predicted"). The fork pin records the sha256 of the loader files of the owner's fork
(integration branch) that the offline checks used, so preflight can say whether the studio copy is
the same.
"""
import hashlib
import io
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tarfile
from pathlib import Path

root, labasm, encode, probe, fork_tools, out = (Path(p) for p in sys.argv[1:7])
sys.path.insert(0, str(root / "integration"))
from g3v10 import Probe  # noqa: E402

KIT = out / "sharc-lab-studio-kit"
NOOP_SHA = "62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38"
# stateless kernels (sync_in/param/sync_out only); pow_n excluded (over budget, G4-A3)
T2 = ["gain_q31", "gain_f32", "attenuverter", "mixer2", "muladd", "clip_knee", "clip_knee_abs", "comp_knee",
      "decay_nest", "shaper2", "ms_width", "q31_pan", "iclamp", "quant", "bitcrush", "field12", "flagrot"]
ROWS_PER = 8
FORK_COMMIT = "6a1f116"
PIN_FILES = ("pulsar_modules.py", "sc_decode.py", "pulsar_boards.py", "pulsard.py", "pulsarctl.py", "sharc_dis.py")
py = sys.executable


def sh(*a, **kw):
    p = subprocess.run([str(x) for x in a], capture_output=True, text=True, **kw)
    if p.returncode:
        raise SystemExit(f"{a[:3]}: rc {p.returncode} {p.stderr[:400]}")
    return p.stdout


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def modules_tsv():
    rows = {}
    for line in (root / "module/kernels/modules.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            f = line.split("\t")
            rows[f[0]] = f
    return rows


def abi(path):
    s = []
    for line in Path(path).read_text().splitlines():
        f = line.split()
        if f and f[0] == "slot":
            s.append({"name": f[2], "kind": f[3], "type": f[4], "addr": int(f[5], 16)})
    return s


def oracle_rows(k, slots):
    rows = []
    a8 = root / "oracle/a8" / f"{k}.tsv"
    if a8.exists():
        lines = [l for l in a8.read_text().splitlines() if not l.startswith("#")]
        hdr = lines[0].split("\t")
        for l in lines[1:]:
            r = dict(zip(hdr, l.split("\t")))
            if r["outcome"] == "ok":
                rows.append((r["tag"], {s["name"]: r[s["name"]] for s in slots if s["kind"] != "sync_out"},
                             {s["name"]: r[s["name"]] for s in slots if s["kind"] == "sync_out"}, "oracle lab.a8kernels.v1"))
    else:
        for r in json.loads((root / "oracle/a8v10/rows.json").read_text())["rows"]:
            if r["kernel"] == k and r["outcome"] == "ok":
                rows.append((r["tag"], r["inputs"], r["out"], "oracle lab.a8v10.v1"))
    return rows


def predicted_rows(k, slots, pr, rng):
    words = sh(labasm, "--extern", "ret_sync=0x8192", "--format", "words", root / "experimental/llvm-sharc/expected" / f"{k}.s").split()
    rows = []
    edge = {"f32": [0x3F800000, 0x3F000000, 0xBF000000, 0x00000000], "i32": [0x7FFFFFFF, 0x40000000, 0xC0000000, 0]}
    n = 0
    while len(rows) < ROWS_PER and n < 200:
        ins = {}
        for s in slots:
            if s["kind"] == "sync_out":
                continue
            if n < 4:
                ins[s["name"]] = edge[s["type"]][(n + len(ins)) % 4]
            elif s["type"] == "f32":
                ins[s["name"]] = struct.unpack("<I", struct.pack("<f", rng.uniform(-1, 1)))[0]
            else:
                ins[s["name"]] = rng.getrandbits(32)
        n += 1
        t = ["pc=9000 stop=8192 max=10000 I7=0 L7=0 pm:8192=000000000000 region:c000:c3ff:rw"]
        t += [f"pm:{0x9000 + a:x}={w}" for a, w in enumerate(words)]
        t += [f"dm:{s['addr']:x}={ins[s['name']]:x}" for s in slots if s["kind"] != "sync_out"]
        head, kv = pr.state("run " + " ".join(t))
        if head["S"] != "ok":
            continue
        o = {s["name"]: "%08x" % kv.get("dm:%x" % s["addr"], 0) for s in slots if s["kind"] == "sync_out"}
        rows.append((f"pred{n}", {a: "%08x" % b for a, b in ins.items()}, o, "lab-predicted (lab::v10, absolute image)"))
    return rows


def main():
    if KIT.exists():
        shutil.rmtree(KIT)
    (KIT / "modules").mkdir(parents=True)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    mt = modules_tsv()
    ex = {"schema": "lab.studio_kit.v1", "decision": "D-032", "operator": "sharc-lab-verification01", "dsp": 3,
          "lab_commit": sh("git", "-C", root, "rev-parse", "HEAD").strip(), "noop": "labnoop.dsp", "modules": {}, "t2": {},
          "fork_pin": {"commit": FORK_COMMIT, "files": {f: sha(fork_tools / f) for f in PIN_FILES if (fork_tools / f).exists()}}}
    # T1: the pinned no-op module
    tsv = sh(encode, root / "module/kernels/noop.kernel.tsv")
    (work / "n.tsv").write_text(tsv)
    sh(py, "-B", root / "module/writer/write_module.py", work / "n.tsv", KIT / "modules/labnoop.dsp", "--kind", "noop")
    if sha(KIT / "modules/labnoop.dsp") != NOOP_SHA:
        raise SystemExit("labnoop.dsp hash differs from the TRIAL-NOOP pin")
    ex["modules"]["labnoop.dsp"] = {"sha256": NOOP_SHA, "numIn": 0, "numSyncOut": 0, "syncCycles": 3, "pm_words": 3,
                                    "dm_words": 6, "exit_sites": [0], "title": "LabNoop"}
    pr = Probe(str(probe))
    rng = random.Random(21065)
    for k in T2:
        f = mt[k]
        src, abip, trips = f[1], f[2], f[3]
        (work / f"{k}.json").write_text(sh(labasm, "--format", "obj", root / src))
        targs = [] if trips == "-" else sum((["--trip", t] for t in trips.split(",")), [])
        name = f"lab_{k}.dsp"
        sh(py, "-B", root / "module/writer/write_kernel_module.py", work / f"{k}.json", root / abip, KIT / "modules" / name,
           "--json", work / f"{k}.facts.json", *targs)
        facts = json.loads((work / f"{k}.facts.json").read_text())
        obj = json.loads((work / f"{k}.json").read_text())
        slots = abi(root / abip)
        pads = sorted(facts["layout"]["inputs"].values(), key=lambda v: v["pad"])
        outs = sorted(facts["layout"]["outputs"].items(), key=lambda x: int(x[0][4:]))
        rows = oracle_rows(k, slots) or predicted_rows(k, slots, pr, rng)
        rows = rows[:4] + rows[4:][:: max(1, (len(rows) - 4) // (ROWS_PER - 4))][: ROWS_PER - 4]
        ex["t2"][name] = [{"tag": t, "in": [int(ins[p["slot"]], 16) for p in pads],
                           "out": [int(o[v["slot"]], 16) for _, v in outs], "source": srcn} for t, ins, o, srcn in rows]
        ex["modules"][name] = {"sha256": sha(KIT / "modules" / name), "kernel": k, "numIn": len(pads), "numSyncOut": len(outs),
                               "syncCycles": facts["syncCycles"], "pm_words": len(obj["words"]),
                               "dm_words": facts["sections"]["seg_mod"]["words"],
                               "exit_sites": [r["word"] for r in obj["relocs"] if r["symbol"] == "ret_sync"],
                               "title": f"Lab {k}", "pads": [p["slot"] for p in pads], "outputs": [v["slot"] for _, v in outs]}
    (KIT / "expected.json").write_text(json.dumps(ex, indent=1, sort_keys=True) + "\n")
    shutil.copyfile(root / "integration/studio_kit/studio_kit.py", KIT / "studio_kit.py")
    shutil.copyfile(root / "integration/studio_kit/README.md", KIT / "README.md")
    names = sorted(str(p.relative_to(KIT)) for p in KIT.rglob("*") if p.is_file())
    (KIT / "SHA256SUMS").write_text("".join(f"{sha(KIT / n)}  {n}\n" for n in names))
    tgz = out / "sharc-lab-studio-kit.tar.gz"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as t:
        for n in sorted(names + ["SHA256SUMS"]):
            ti = t.gettarinfo(str(KIT / n), arcname=f"sharc-lab-studio-kit/{n}")
            ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, 0, "", ""
            ti.mode = 0o755 if n.endswith(".py") else 0o644
            with open(KIT / n, "rb") as fh:
                t.addfile(ti, fh)
    import gzip
    with open(tgz, "wb") as fo, gzip.GzipFile(filename="", mode="wb", fileobj=fo, mtime=0) as g:
        g.write(buf.getvalue())
    print(f"kit: {tgz} sha256 {sha(tgz)}; {len(ex['t2'])} T2 modules, "
          f"{sum(len(r) for r in ex['t2'].values())} rows")


if __name__ == "__main__":
    main()
