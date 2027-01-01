"""Run a packaged module on lab::v11 as pulsard runs it (shared by replay_v11.py and build_kit.py --variant t2b).

ModuleRunner(root, probe, work).run(dsp_path, inputs, mode1) relocates the module with the lab loader
(module/loader/link_image.py, reimpl, DSP 3, first fit on the lab OS stub). Input pads point at 2-word
value slots holding the input words, both halves, as pulsard `set` writes them. Two samples run, with I7 = 0
and then 1. It returns (status, [[half0, half1] per sync output in _out<j> order]).

step(path, ins, mode1, mem) runs the same two samples starting from mem, the data memory a previous step left
(None: the fresh image), and returns (status, outputs, mem). It carries a module's private words across calls,
as a module that stays loaded keeps them (D-049, stateful sequences). mode1 None omits the MODE1 key (lab::v10).
ModuleRunner(..., extra="UNK=100000") adds state keys to every run (D-052: with the v16 probe, sz unknown at entry,
so a module that reads SZ before its own BTST stops with unsupported_state).
step(..., async_pads=(i, ...)) gives those pads a 1-word value (round 9, async_in).
step(..., i7s=(i7,)) runs one sample only (D-053: the rnd32 chain runs the modules of one DSP sample by sample, each
with the MODE1 the module before it left); after a step, .seen lists (MODE1, SET) after each sample (v17 probe).
driver= picks the lab loader's sync-block model (link_image.py --driver): "739a2a6" (default; the rounds <= 6 and T2b
records, blocks 0x20 apart) or "f13e583" (the round 7 pin, blocks 0x40 apart, D-052).
"""
import json
import os
import subprocess
import sys

RET, VAL = 0x8192, 0xD800


class ModuleRunner:
    def __init__(self, root, probe, work, extra="", driver="739a2a6"):
        sys.path.insert(0, os.path.join(root, "integration"))
        from g3v10 import Probe
        self.root, self.work, self.pr, self.images, self.extra, self.driver = root, work, Probe(probe), {}, extra, driver

    def image(self, path, nin):
        if path not in self.images:
            w = os.path.join(self.work, "img-" + os.path.basename(path))
            os.makedirs(w, exist_ok=True)
            a = [sys.executable, "-B", os.path.join(self.root, "module/loader/link_image.py"), path, "--dsp", "3",
                 "--loader", "reimpl", "--driver", self.driver, "--work", w]
            for i in range(nin):
                a += ["--input", "input%d=%#x" % (i, VAL + 2 * i)]
            self.images[path] = json.loads(subprocess.run(a, capture_output=True, text=True, check=True).stdout)
        return self.images[path]

    def run(self, path, ins, mode1):
        st, outs, _ = self.step(path, ins, mode1, None)
        return st, outs

    def step(self, path, ins, mode1, mem, i7s=(0, 1), async_pads=()):
        """async_pads (round 9): indices of async_in pads. Their value is one word (pulsard's set_in_pad: a 1-word
        cell, fork f13e583 pulsar_modules.py:896-902); the word after it gets the value's complement, so a module that
        read such a pad with I7 (the odd sample) would see a wrong word."""
        img = self.image(path, len(ins))
        self.seen = []  # per sample run: (MODE1, SET) after it, when the probe prints them (v17probe, D-053)
        pm = int(img["seg_sync"]["base"], 16)
        dm = {int(img["seg_mod"]["base"], 16) + j: int(w, 16) for j, w in enumerate(img["seg_mod"]["words"])}
        if mem is not None:
            dm.update(mem)
        for i, v in enumerate(ins):
            dm[VAL + 2 * i] = dm[VAL + 2 * i + 1] = v
            if i in async_pads:
                dm[VAL + 2 * i + 1] = v ^ 0xFFFFFFFF
        for i7 in i7s:
            t = ["pc=%x stop=%x max=200000%s I7=%x L7=0 pm:%x=000000000000 region:c000:dfff:rw%s"
                 % (pm, RET, "" if mode1 is None else " MODE1=%08x" % mode1, i7, RET, " " + self.extra if self.extra else "")]
            t += ["pm:%x=%s" % (pm + a, w) for a, w in enumerate(img["seg_sync"]["words"])]
            t += ["dm:%x=%x" % (a, v) for a, v in dm.items()]
            head, kv = self.pr.state("run " + " ".join(t))
            if head["S"] != "ok":
                return head["S"], None, dm
            if "MODE1" in kv:
                self.seen.append((kv["MODE1"], kv.get("SET", 0)))
            dm.update({int(k[3:], 16): v for k, v in kv.items() if k.startswith("dm:")})
        outs = [int(img["outputs"]["_out%d" % j], 16) for j in range(len(img["outputs"]))]
        return "ok", [[dm.get(s, 0), dm.get(s + 1, 0)] for s in outs], dm

    def priv(self, path, nin):
        """DM address of the module's first private word (_priv), or None."""
        p = self.image(path, nin).get("private") or {}
        return int(p["base"], 16) if p.get("base") and p.get("words") else None
