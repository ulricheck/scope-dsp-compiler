#!/usr/bin/env python3
"""llvm_sharc.asm.<kernel> / llvm_sharc.v7.asm.<kernel>: compile kernels/<k>.ll
with abi/<k>.abi and compare the assembly with expected/<k>.s, the contract
v0.7 logical listing with expected/<k>.v7.tsv and, for the original kernels
(without --v7), the contract v0.2 listing (or the refusal note) with
expected/<k>.tsv / expected/<k>.nolisting. With --v8 (contract v0.8
kernels) the v0.8 listing is compared with expected/<k>.v8.tsv, and the v0.7
listing must be refused (exit 3, no file). With --v9 (contract v0.9 kernels,
DAG1 addressing) the v0.9 listing is compared with expected/<k>.v9.tsv and
both the v0.7 and the v0.8 listing must be refused. With --v10 (contract
v0.10 kernels, the shifter) the v0.10 listing is compared with
expected/<k>.v10.tsv and the v0.7, v0.8 and v0.9 listings must be refused.
With --v11 (IR-SUBSET-V11.md kernels: compares as values, unsigned compares)
the v0.10-format listing (--listing10) is compared with expected/<k>.v11.tsv
and the v0.7 listing must be refused (the kernels use v0.8 integer forms).
Also checks structural properties independent of the expected text.
Variants compile an existing kernel with extra sharc-kc options (VARIANTS).
Usage: check_asm.py <sharc-kc> <llvm-sharc dir> <kernel> [--v7 | --v8 | --v9 | --v10 | --v11] [--update]"""
import os
import re
import subprocess
import sys
import tempfile

VARIANTS = {
    # name: (source kernel, extra sharc-kc options)
    "clip_knee_abs": ("clip_knee", ["--abs-branches"]),
}


SHIFTER = re.compile(r"(?:(R\d+) = )?(?:(R\d+) OR )?(LSHIFT|ASHIFT|ROT|BSET|BCLR|BTGL|BTST|FEXT|FDEP) (R\d+) BY (\S+?)( \(SE\))?;$")


def shifter_rules(body):
    """IR-SUBSET-V10.md section 6: immediates inside the emitted ranges (so the
    data8 field is its own sign extension, O10-1), fields inside DOMAIN_V10,
    OR forms tied, no BTST, and no shifter op between a flag setter and its
    conditional reader (the reader directly follows the setter)."""
    errors = []
    prev_shifter = False
    for l in body:
        m = SHIFTER.search(l)
        if l.startswith("IF ") and prev_shifter:
            errors.append(f"a shifter op directly before a conditional instruction: {l}")
        prev_shifter = bool(m)
        if not m:
            continue
        rn, rz, op, _, by, _ = m.groups()
        if op == "BTST":
            errors.append(f"BTST emitted: {l}")
        if rz is not None and rz != rn:
            errors.append(f"OR form whose Rn is not its OR operand: {l}")
        if re.fullmatch(r"R\d+", by):
            continue
        if op in ("FEXT", "FDEP"):
            f = re.fullmatch(r"(\d+):(\d+)", by)
            if not f or int(f.group(2)) < 1 or int(f.group(1)) + int(f.group(2)) > 32:
                errors.append(f"field outside DOMAIN_V10 section 3: {l}")
            continue
        try:
            n = int(by)
        except ValueError:
            errors.append(f"shifter operand not a number: {l}")
            continue
        lo, hi = (0, 31) if op in ("BSET", "BCLR", "BTGL", "BTST") else (-31, 31)
        if not lo <= n <= hi or (op in ("LSHIFT", "ASHIFT", "ROT") and n == 0):
            errors.append(f"shifter immediate outside the emitted range: {l}")
    return errors


def structural(asm, k, v9=False, v10=False):
    """Returns (errors, instruction count)."""
    raw = asm.splitlines()
    try:
        start = raw.index(f"{k}_sync:") + 1
        end = raw.index(".ENDSEG;")
    except ValueError:
        return ["missing entry label or .ENDSEG"], 0
    lines = [l.split("/*")[0].strip() for l in raw[start:end]]
    labels = {l[:-1] for l in lines if l.endswith(":")}
    body = [l for l in lines if not l.endswith(":")]
    errors = []
    exits = [i for i, l in enumerate(lines) if l == "JUMP ret_sync (DB);"]
    if len(exits) != 1:
        errors.append("exactly one `JUMP ret_sync (DB);` must exist")
    else:
        tail = lines[exits[0] + 1:]
        slots = tail[:2]
        if len(slots) != 2 or any(l.endswith(":") for l in slots):
            errors.append("`JUMP ret_sync (DB);` must be followed by exactly two delay-slot instructions")
        rest = tail[2:]
        if rest and not rest[0].endswith(":"):
            errors.append("only internal functions (a label) may follow the exit delay slots")
        if any(re.match(r"(IF \w+ )?(JUMP|CALL|RTS|LCNTR)", l) for l in slots):
            errors.append("a branch or DO in an exit delay slot")
    for l in body:
        if not l.endswith(";"):
            errors.append(f"instruction without ';': {l}")
        for r in re.findall(r"\b[RF](\d+)\b", l):
            if int(r) > 15:
                errors.append(f"register out of range: {l}")
        for t in re.findall(r"\(PC, ([^)]*)\)", l):
            if t not in labels:
                errors.append(f"PC-relative target is not a label of this file: {l}")
        m = re.match(r"LCNTR = (R\d+|\d+), DO (\S+) UNTIL LCE;$", l)
        if l.startswith("LCNTR") and (not m or m.group(2) not in labels):
            errors.append(f"DO must name a label of this file as its end (asm21k stores numeric ends raw): {l}")
    if not v9 and any(re.search(r"DM\([^)]*,\s*I(?!7\))", l) for l in body):
        errors.append("sync access through an I register other than I7")
    if v9:
        # IR-SUBSET-V9.md section 2: I7 is never postmodified and never written; I7/L7/B7/M7 are not set.
        for l in body:
            if re.search(r"DM\(I7,", l) or re.match(r"(IF \w+ )?[IMLB]7 =", l):
                errors.append(f"I7, M7, L7 or B7 written or I7 postmodified: {l}")
            if re.match(r"IF ", l) and "DM(" in l:
                errors.append(f"conditional move: {l}")
        for r in sorted(set(re.findall(r"\b([IB]\d)\b", " ".join(body)))):
            if r[0] == "I" and r != "I7" and not any(re.match(rf"(I|B){r[1]} = ", l) for l in body):
                errors.append(f"{r} is used but never set explicitly")
    if v10:
        errors += shifter_rules(body)
    return errors, len(body)


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    kc, root, k = sys.argv[1:4]
    update = "--update" in sys.argv[4:]
    v11 = "--v11" in sys.argv[4:]
    v10 = "--v10" in sys.argv[4:] or v11
    v9 = "--v9" in sys.argv[4:]
    v8 = "--v8" in sys.argv[4:]
    v7 = "--v7" in sys.argv[4:] or v8 or v9 or v10
    src, extra = VARIANTS.get(k, (k, []))
    exp = os.path.join(root, "expected")
    with tempfile.TemporaryDirectory() as td:
        s_path, l_path, l7_path, l8_path = (os.path.join(td, k + x) for x in (".s", ".tsv", ".v7.tsv", ".v8.tsv"))
        cmd = [kc, os.path.join(root, "kernels", src + ".ll"), "--abi", os.path.join(root, "abi", src + ".abi"),
               "-o", s_path, "--listing7", l7_path] + extra
        if v10:
            l9_path, l10_path = (os.path.join(td, k + x) for x in (".v9.tsv", ".v10.tsv"))
            cmd = cmd[:-2] + ["--listing10", l10_path]
            refuse = (("--listing7", l7_path, "uses contract v0.8 forms"),) if v11 else (
                ("--listing7", l7_path, "uses contract v0.10 forms"), ("--listing8", l8_path, "uses contract v0.10 forms"),
                ("--listing9", l9_path, "uses contract v0.10 forms"))
            for flag, path, want in refuse:
                q = subprocess.run(cmd[:-2] + [flag, path], capture_output=True, text=True)
                if q.returncode != 3 or os.path.exists(path) or want not in q.stderr:
                    print(f"FAIL: a {'V11' if v11 else 'v0.10'} kernel must refuse {flag} (exit {q.returncode})\n{q.stderr}")
                    return 1
        elif v9:
            l9_path = os.path.join(td, k + ".v9.tsv")
            cmd = cmd[:-2] + ["--listing9", l9_path]
            for flag, path, want in (("--listing7", l7_path, "uses contract v0.9 forms"),
                                     ("--listing8", l8_path, "uses contract v0.9 forms")):
                q = subprocess.run(cmd[:-2] + [flag, path], capture_output=True, text=True)
                if q.returncode != 3 or os.path.exists(path) or want not in q.stderr:
                    print(f"FAIL: a v0.9 kernel must refuse {flag} (exit {q.returncode})\n{q.stderr}")
                    return 1
        elif v8:
            cmd += ["--listing8", l8_path]
        elif not v7:
            cmd += ["--listing", l_path]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode not in (0, 3):
            print(f"FAIL: sharc-kc exit {p.returncode}\n{p.stderr}")
            return 1
        if v8 and (p.returncode != 3 or os.path.exists(l7_path) or "uses contract v0.8 forms" not in p.stderr):
            print(f"FAIL: a v0.8 kernel must refuse the v0.7 listing (exit {p.returncode})\n{p.stderr}")
            return 1
        asm = open(s_path).read()
        listing7 = open(l10_path if v10 else l9_path if v9 else l8_path if v8 else l7_path).read()
        listing = open(l_path).read() if (p.returncode == 0 and not v7) else None
        note = p.stderr.strip().split("note: ", 1)[-1] + "\n" if p.returncode == 3 else None
    errors, n = structural(asm, src, v9, v10)  # a variant keeps the source kernel's entry label
    if errors:
        print("FAIL structural:\n  " + "\n  ".join(errors))
        return 1
    targets = [(os.path.join(exp, k + ".s"), asm), (os.path.join(exp, k + (".v11.tsv" if v11 else ".v10.tsv" if v10 else ".v9.tsv" if v9 else ".v8.tsv" if v8 else ".v7.tsv")), listing7)]
    if not v7:
        if listing is not None:
            targets.append((os.path.join(exp, k + ".tsv"), listing))
        else:
            targets.append((os.path.join(exp, k + ".nolisting"), note))
    for path, text in targets:
        if update:
            open(path, "w").write(text)
            print(f"updated {path}")
            continue
        if not os.path.exists(path):
            print(f"FAIL: missing expected file {path}")
            return 1
        want = open(path).read()
        if want != text:
            print(f"FAIL: {os.path.basename(path)} differs\n--- expected\n{want}--- got\n{text}")
            return 1
    if v11:
        print(f"OK {k}: {n} instructions, IR-SUBSET-V11 kernel, v0.10-format listing")
    elif v10:
        print(f"OK {k}: {n} instructions, contract v0.10 listing")
    elif v9:
        print(f"OK {k}: {n} instructions, contract v0.9 listing")
    elif v8:
        print(f"OK {k}: {n} instructions, contract v0.8 listing")
    elif v7:
        print(f"OK {k}: {n} instructions, contract v0.7 listing")
    else:
        print(f"OK {k}: {n} instructions, listing {'yes' if listing else 'no (' + note.strip() + ')'}, v0.7 listing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
