#!/usr/bin/env python3
"""Load a module host-only at a placement with an input link map; print the linked image as JSON.

    link_image.py MODULE.dsp [--pm-base ADDR] [--dm-base ADDR] [--dsp N]
                  [--input inputN=ADDR ...] [--map MAP.json]
                  [--loader reimpl|upstream|both] [--sndpulsar DIR] [--pin NAME] [--work DIR]
                  [--abi KERNEL.abi] [--shared-outputs all|none|J,K,...]
                  [--driver f13e583|739a2a6] [--rate HZ] [--pc-window N|stereo|bridge16|bridge64|glide]
                  [--used N] [--value inputN=V ...] [--table NAME=V0,V1,... | NAME[E]=V ...]

MAP.json is {"input0": "0xC100", ...} (inputN -> DM address of the source sync slot);
--input adds or overrides entries. An unlinked input reads `_null` (DOC-3P).
--shared-outputs names the sync outputs read on another DSP (or by the PC): each gets
its own slot in the DSP's sync block (alloc_sync_output), in ascending order; every
other output keeps its own seg_mod word, as in the driver. Default `all` (the worst
case). Placement defaults to the loader's first fit.

--driver selects the sync-block model of the studio path Rack(board=PULSAR2), by the
snd-pulsar fork commit (module/SYNC-SLOTS.md): f13e583 (default, the module lane pin
from round 7) puts DSP d's block at 0xC080 + 0x40 d, 28 slots on DSPs 0-4 and 156 on
DSP 5; 739a2a6 (also 6a1f116 and ff06f21) at 0xC080 + 0x20 d, 12 and 236. It changes
the slot addresses and the capacity only. With an upstream loader the model follows
the checkout's pin (ff06f21, 6a1f116 -> 739a2a6; f13e583 -> f13e583); an explicit
--driver that differs from it is an error (exit 2).

--rate (default 44100), --pc-window (default 66 = bridge64) and --used (slots already in use on
all DSPs, default 0) model the daemon's bus check of f13e583 (pulsard.py _fresh_slots/bus_words):
a module gets at most min(block capacity, bus_words(rate) - 1 - pc_window - used) slots, else
"the bus between the DSPs is full". Not checked under 739a2a6. The upstream host-only loader
(pulsar_modules) has no bus check; upstream_harness.py `bus` compares with the daemon's code.

--value inputN=V gives input N a host value as set_in_pad does (pulsar_modules.py:888-905): a cell from
the DSP heap after the load, 1 word and one `set` for an async pad (type & 0xC000 == 0), 2 words and
`both` (f13e583) or two `set` (739a2a6) for a sync pad; the input is linked to the cell. The image
lists `input_kinds` (sync/async per pad) and `value_ops` (module/ASYNC-PADS.md phase 1).

--table NAME=V0,V1,... writes a param_array table after the load as the host would, through
module_set_value (f13e583 pulsar_modules.py:911-920): NAME is the module's defined C_EXT DM symbol
(the writer's `<instance>.<slot>`, WRITER.md s.8.4), value e goes to section base + (value - vaddr) + e.
NAME[E]=V writes one index E (no bounds check, as in the pin). The image lists `table_ops`
(module/TABLES.md).

Output (schema lab.module.image.v1): the relocated and linked seg_sync words with
their PM base, the seg_mod base and initial contents (input words linked, private
region as in the file, circ pointers relocated), the resolved input addresses, the
allocated slot per _out<j>, the private-region base, the entry and the exit sites.

--loader reimpl (default) uses loader/reimpl_check.py (no upstream code). upstream
runs the pinned snd-pulsar host-only loader through loader/upstream_harness.py
(LAB_SNDPULSAR_DIR or --sndpulsar; exit 77 if absent; the pin, ff06f21 or the
fork 6a1f116 or f13e583, is detected from the file hashes, --pin requires one). both runs the two and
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


def parse_values(items: list[str]) -> dict[int, int]:
    out = {}
    for item in items:
        k, sep, v = item.partition("=")
        m = re.fullmatch(r"input(0|[1-9]\d*)", k)
        if not sep or not m:
            raise ValueError(f"--value {item!r} is not inputN=V")
        out[int(m.group(1))] = int(v, 0) & 0xFFFFFFFF
    return out


def parse_tables(items: list[str]) -> list[tuple[str, int, int]]:
    """--table NAME=V0,V1,... (index 0, 1, ...) or NAME[E]=V (one index): module_set_value writes."""
    out = []
    for item in items:
        k, sep, v = item.partition("=")
        m = re.fullmatch(r"([A-Za-z_]\w*\.[A-Za-z_]\w*|[A-Za-z_]\w*)(?:\[(-?\d+)\])?", k, re.ASCII)
        if not sep or not m or not v:
            raise ValueError(f"--table {item!r} is not NAME=V0,V1,... or NAME[E]=V")
        vals = [int(x, 0) & 0xFFFFFFFF for x in v.split(",")]
        if m.group(2) is not None:
            if len(vals) != 1:
                raise ValueError(f"--table {item!r}: one value with an index")
            out.append((m.group(1), int(m.group(2)), vals[0]))
        else:
            out += [(m.group(1), e, x) for e, x in enumerate(vals)]
    return out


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
    ap.add_argument("--driver", choices=reimpl_check.DRIVERS, default=None,
                    help=f"sync-block model (default {reimpl_check.DEFAULT_DRIVER}, or the upstream pin's)")
    ap.add_argument("--rate", type=int, default=reimpl_check.DEFAULT_RATE, choices=reimpl_check.RATES)
    ap.add_argument("--pc-window", default=str(reimpl_check.DEFAULT_PC_WINDOW))
    ap.add_argument("--used", type=int, default=0)
    ap.add_argument("--value", action="append", default=[], metavar="inputN=V")
    ap.add_argument("--table", action="append", default=[], metavar="NAME=V0,V1,...")
    a = ap.parse_args(argv)
    try:
        pcw = reimpl_check.PC_WINDOW.get(a.pc_window)
        pcw = int(a.pc_window, 0) if pcw is None else pcw
        bus_kw = {"rate": a.rate, "pc_window": pcw, "used": a.used}
        kw = {"pm_base": a.pm_base, "dm_base": a.dm_base, "inputs": parse_map(a), "dsp": a.dsp,
              "shared": reimpl_check.parse_shared(a.shared_outputs), "values": parse_values(a.value),
              "tables": parse_tables(a.table)}
    except (ValueError, OSError) as e:
        print(f"link_image: {e}", file=sys.stderr)
        return 2
    driver = a.driver
    if a.loader in ("upstream", "both"):
        import upstream_harness as H
        why = H.verify_checkout(a.sndpulsar, a.pin)
        if why:
            print(f"SKIP: {why}", file=sys.stderr)
            return 77
        pinned = reimpl_check.PIN_DRIVER[H.ACTIVE["pin"]]
        if driver is not None and driver != pinned:
            print(f"link_image: --driver {driver} differs from the upstream pin {H.ACTIVE['pin']} "
                  f"(sync-block model {pinned})", file=sys.stderr)
            return 2
        driver = pinned
    try:
        images = {}
        if a.loader in ("reimpl", "both"):
            images["reimpl"] = reimpl_check.link_image(a.module, **kw, driver=driver, **bus_kw)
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
