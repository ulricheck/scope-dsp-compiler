"""Run a packaged module on lab::v11 as pulsard runs it (shared by replay_v11.py and build_kit.py --variant t2b).

ModuleRunner(root, probe, work).run(dsp_path, inputs, mode1) relocates the module with the lab loader
(module/loader/link_image.py, reimpl, DSP 3, first fit on the lab OS stub). Input pads point at 2-word
value slots holding the input words, both halves, as pulsard `set` writes them. Two samples run, with I7 = 0
and then 1. It returns (status, [[half0, half1] per sync output in _out<j> order]).
"""
import json
import os
import subprocess
import sys

RET, VAL = 0x8192, 0xD800


class ModuleRunner:
    def __init__(self, root, probe, work):
        sys.path.insert(0, os.path.join(root, "integration"))
        from g3v10 import Probe
        self.root, self.work, self.pr, self.images = root, work, Probe(probe), {}

    def image(self, path, nin):
        if path not in self.images:
            w = os.path.join(self.work, "img-" + os.path.basename(path))
            os.makedirs(w, exist_ok=True)
            a = [sys.executable, "-B", os.path.join(self.root, "module/loader/link_image.py"), path, "--dsp", "3",
                 "--loader", "reimpl", "--work", w]
            for i in range(nin):
                a += ["--input", "input%d=%#x" % (i, VAL + 2 * i)]
            self.images[path] = json.loads(subprocess.run(a, capture_output=True, text=True, check=True).stdout)
        return self.images[path]

    def run(self, path, ins, mode1):
        img = self.image(path, len(ins))
        pm = int(img["seg_sync"]["base"], 16)
        dm = {int(img["seg_mod"]["base"], 16) + j: int(w, 16) for j, w in enumerate(img["seg_mod"]["words"])}
        for i, v in enumerate(ins):
            dm[VAL + 2 * i] = dm[VAL + 2 * i + 1] = v
        for i7 in (0, 1):
            t = ["pc=%x stop=%x max=200000 MODE1=%08x I7=%x L7=0 pm:%x=000000000000 region:c000:dfff:rw"
                 % (pm, RET, mode1, i7, RET)]
            t += ["pm:%x=%s" % (pm + a, w) for a, w in enumerate(img["seg_sync"]["words"])]
            t += ["dm:%x=%x" % (a, v) for a, v in dm.items()]
            head, kv = self.pr.state("run " + " ".join(t))
            if head["S"] != "ok":
                return head["S"], None
            dm.update({int(k[3:], 16): v for k, v in kv.items() if k.startswith("dm:")})
        outs = [int(img["outputs"]["_out%d" % j], 16) for j in range(len(img["outputs"]))]
        return "ok", [[dm.get(s, 0), dm.get(s + 1, 0)] for s in outs]
