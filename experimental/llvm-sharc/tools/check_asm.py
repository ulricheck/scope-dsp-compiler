#!/usr/bin/env python3
"""llvm_sharc.asm.<kernel>: compile kernels/<k>.ll with abi/<k>.abi and compare
the assembly and the contract v0.2 logical listing (or the refusal note) with
expected/<k>.s and expected/<k>.tsv / expected/<k>.nolisting. Also checks
structural properties independent of the expected text.
Usage: check_asm.py <sharc-kc> <llvm-sharc dir> <kernel> [--update]"""
import os
import re
import subprocess
import sys
import tempfile


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    kc, root, k = sys.argv[1:4]
    update = "--update" in sys.argv[4:]
    exp = os.path.join(root, "expected")
    with tempfile.TemporaryDirectory() as td:
        s_path, l_path = os.path.join(td, k + ".s"), os.path.join(td, k + ".tsv")
        p = subprocess.run([kc, os.path.join(root, "kernels", k + ".ll"), "--abi", os.path.join(root, "abi", k + ".abi"),
                            "-o", s_path, "--listing", l_path], capture_output=True, text=True)
        if p.returncode not in (0, 3):
            print(f"FAIL: sharc-kc exit {p.returncode}\n{p.stderr}")
            return 1
        asm = open(s_path).read()
        listing = open(l_path).read() if p.returncode == 0 else None
        note = p.stderr.strip().split("note: ", 1)[-1] + "\n" if p.returncode == 3 else None
    # Structural checks (independent of expected text).
    raw = asm.splitlines()
    try:
        start = raw.index(f"{k}_sync:") + 1
        end = raw.index(".ENDSEG;")
    except ValueError:
        print("FAIL structural: missing entry label or .ENDSEG")
        return 1
    body = [l.split("/*")[0].strip() for l in raw[start:end]]
    errors = []
    jumps = [i for i, l in enumerate(body) if l.startswith("JUMP")]
    if len(jumps) != 1 or jumps[0] != len(body) - 3 or body[jumps[0]] != "JUMP ret_sync (DB);":
        errors.append("exactly one `JUMP ret_sync (DB);` followed by two delay slots must end the body")
    for l in body:
        if not l.endswith(";"):
            errors.append(f"instruction without ';': {l}")
        for r in re.findall(r"\b[RF](\d+)\b", l):
            if int(r) > 15:
                errors.append(f"register out of range: {l}")
    if any(re.search(r"DM\([^)]*,\s*I(?!7\))", l) for l in body):
        errors.append("sync access through an I register other than I7")
    if errors:
        print("FAIL structural:\n  " + "\n  ".join(errors))
        return 1
    targets = [(os.path.join(exp, k + ".s"), asm)]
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
    print(f"OK {k}: {len(body)} instructions, listing {'yes' if listing else 'no (' + note.strip() + ')'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
