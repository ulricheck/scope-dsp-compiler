#!/usr/bin/env python3
"""Load a module host-only at a placement with an input link map; print the linked image as JSON.

    link_image.py MODULE.dsp [--pm-base ADDR] [--dm-base ADDR] [--dsp N]
                  [--input inputN=ADDR ...] [--map MAP.json]
                  [--loader reimpl|upstream|both] [--sndpulsar DIR] [--pin NAME] [--work DIR]
                  [--abi KERNEL.abi] [--shared-outputs all|none|J,K,...]

MAP.json is {"input0": "0xC100", ...} (inputN -> DM address of the source sync slot);
--input adds or overrides entries. An unlinked input reads `_null` (DOC-3P).
--shared-outputs names the sync outputs read on another DSP (or by the PC): each gets
its own slot in the DSP's sync block (alloc_sync_output), in ascending order; every
other output keeps its own seg_mod word, as in the driver. Default `all` (the worst
case; DSPs 0-4 hold 12 slots, DSP 5 236, module/SYNC-SLOTS.md). Placement defaults
to the loader's first fit.

Output (schema lab.module.image.v1): the relocated and linked seg_sync words with
their PM base, the seg_mod base and initial contents (input words linked, private
region as in the file, circ pointers relocated), the resolved input addresses, the
allocated slot per _out<j>, the private-region base, the entry and the exit sites.

--loader reimpl (default) uses loader/reimpl_check.py (no upstream code). upstream
runs the pinned snd-pulsar host-only loader through loader/upstream_harness.py
(LAB_SNDPULSAR_DIR or --sndpulsar; exit 77 if absent; the pin, ff06f21 or the
fork 6a1f116, is detected from the file hashes, --pin requires one). both runs the two and
exits 1 unless the images are identical.

--abi (G4-A4, MODULE-PACKAGING.md s.9): the kernel .abi is re-read here (slot layout
only) and the private words past it are reported as `private.scratch` (offset and DM
address per scratch word; they may change during a run and are not state). Without
--abi `private.scratch` is null (unknown). Exit 1 if the module has fewer private words
than the layout or a scratch word is not 0 in the linked image. The OS image is the synthetic stub of
loader/os_stub.py, so the PM/DM placement is synthetic (real OS images reserve more).
Exit: 0 ok, 1 rejected or mismatch, 2 usage, 77 upstream checkout absent.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import reimpl_check  # noqa: E402


def parse_map(a) -> dict[int, int]:
    raw: dict[str, str | int] = {}
    if a.map:
        with open(a.map, encoding="utf-8") as fh:
            raw.update(json.load(fh))
    for item in a.input:
        k, sep, v = item.partition("=")
        if not sep:
            raise ValueError(f"--input {item!r} is not inputN=ADDR")
        raw[k] = v
    out = {}
    for k, v in raw.items():
        m = re.fullmatch(r"input(0|[1-9]\d*)", k)
        if not m:
            raise ValueError(f"link map key {k!r} is not inputN")
        out[int(m.group(1))] = int(v, 0) if isinstance(v, str) else int(v)
    return out


def slot_words(path: str) -> int:
    """Private words of the s.2 slot layout (state 1, arrays N, circ L + 1), from the .abi alone."""
    n = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            t = line.split("#", 1)[0].split()
            if not t or t[0] != "slot":
                continue
            if t[3] == "state":
                n += 1
            elif t[3] in ("state_array", "param_array"):
                n += int(t[6], 0)
            elif t[3] == "circ":
                n += int(t[6], 0) + 1
            elif t[3] not in ("sync_in", "param", "sync_out"):
                raise ValueError(f"{path}: unknown slot kind {t[3]!r}")
    return n


def add_scratch(img: dict, abi: str | None) -> None:
    pv = img["private"]
    if abi is None:
        pv["scratch"] = None
        return
    n = slot_words(abi)
    if pv["words"] < n:
        raise reimpl_check.LoaderReject(f"module has {pv['words']} private words, the .abi layout needs {n}")
    base, modb = (int(pv["base"], 16) if pv["base"] else 0), int(img["seg_mod"]["base"], 16)
    pv["slot_words"] = n
    pv["scratch"] = []
    for k in range(n, pv["words"]):
        a = base + k
        if int(img["seg_mod"]["words"][a - modb], 16) != 0:
            raise reimpl_check.LoaderReject(f"scratch word _priv + {k} is not 0 in the linked image (G4-A4)")
        pv["scratch"].append({"off": k, "addr": f"0x{a:04x}"})


def run_upstream(root: str, module: str, kw: dict, work: str | None, pin: str | None = None) -> dict:
    import upstream_harness as H
    why = H.verify_checkout(root, pin)
    if why:
        raise FileNotFoundError(why)
    H.install_guard()
    _, pm, _ = H.import_upstream(root)
    with tempfile.TemporaryDirectory(prefix="link_image_", dir=work) as tmp:
        stub = os.path.join(tmp, "os_stub.21k")
        H.build_os_stub(stub)
        img, extra = H.upstream_image(pm, module, stub, tmp, **kw)
    if extra["bad_targets"]:
        raise reimpl_check.LoaderReject(f"check_code: targets outside uploaded code {extra['bad_targets']}")
    return img


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module")
    ap.add_argument("--pm-base", type=lambda s: int(s, 0))
    ap.add_argument("--dm-base", type=lambda s: int(s, 0))
    ap.add_argument("--dsp", type=int, default=1)
    ap.add_argument("--input", action="append", default=[], metavar="inputN=ADDR")
    ap.add_argument("--map")
    ap.add_argument("--loader", choices=("reimpl", "upstream", "both"), default="reimpl")
    ap.add_argument("--sndpulsar", default=os.environ.get("LAB_SNDPULSAR_DIR", ""))
    ap.add_argument("--pin", default=None, help="require this upstream pin (upstream_harness.PINS)")
    ap.add_argument("--work")
    ap.add_argument("--abi")
    ap.add_argument("--shared-outputs", default="all", metavar="all|none|J,K,...")
    a = ap.parse_args(argv)
    try:
        kw = {"pm_base": a.pm_base, "dm_base": a.dm_base, "inputs": parse_map(a), "dsp": a.dsp,
              "shared": reimpl_check.parse_shared(a.shared_outputs)}
    except (ValueError, OSError) as e:
        print(f"link_image: {e}", file=sys.stderr)
        return 2
    try:
        images = {}
        if a.loader in ("reimpl", "both"):
            images["reimpl"] = reimpl_check.link_image(a.module, **kw)
        if a.loader in ("upstream", "both"):
            images["upstream"] = run_upstream(a.sndpulsar, a.module, kw, a.work, a.pin)
    except FileNotFoundError as e:
        print(f"SKIP: {e}", file=sys.stderr)
        return 77
    except (reimpl_check.LoaderReject, OSError, RuntimeError) as e:
        print(f"link_image: {e}", file=sys.stderr)
        return 1
    except Exception as e:                       # upstream LinkError and friends
        print(f"link_image: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    vals = list(images.values())
    if any(v != vals[0] for v in vals):
        diff = sorted(k for k in vals[0] if any(v.get(k) != vals[0].get(k) for v in vals))
        print(f"link_image: loaders disagree in {diff}", file=sys.stderr)
        return 1
    out = dict(vals[0])
    try:
        add_scratch(out, a.abi)
    except (reimpl_check.LoaderReject, OSError, ValueError, IndexError) as e:
        print(f"link_image: {e}", file=sys.stderr)
        return 1
    out["loaders"] = sorted(images)
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
