#!/usr/bin/env python3
"""Mutation-sensitivity check for lab::v4::decode (manual; not a CTest, it rebuilds once per mutant).

Usage: python3 decoder/tests/mutants_v4.py [WORKDIR]

Copies the tracked and untracked-but-not-ignored files of this checkout into
WORKDIR (default: a new temporary directory), configures one build there with
GCC 13, and for each mutant below rewrites decoder/src/decode_v4.cpp, rebuilds
decoder_v4_test and runs the four decoder.v4.* modes against cases_v4.tsv.
A mutant is killed if any mode fails. Exit status 1 if any mutant survives.
Offline; touches nothing outside WORKDIR. Build parallelism: LAB_JOBS.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = "decoder/src/decode_v4.cpp"

# (name, exact text, replacement). Each text must occur exactly once.
MUTANTS = [
    ("mf blank bits ignored", "if (bits(w, 39, 38) != 0 || bits(w, 32, 23) != 0) return true;", ""),
    ("mf cond ignored", "if (!cond_of(bits(w, 37, 33), c)) return true;\n  Instruction ins{};",
     "cond_of(bits(w, 37, 33), c);\n  Instruction ins{};"),
    ("dual add/sub selector 0111 (fixed)", "bits(f, 21, 16) == 0b00'1111", "bits(f, 21, 16) == 0b00'0111"),
    ("dual add/sub ignores CU", "bits(f, 21, 16) == 0b00'1111", "bits(f, 19, 16) == 0b1111"),
    ("addsub ra==rs allowed", "if (ins.ra == ins.rs) return true;", ""),
    ("addsub sum/difference swapped", "ins.rs = u(bits(f, 15, 12));\n    ins.ra = u(bits(f, 11, 8));",
     "ins.ra = u(bits(f, 15, 12));\n    ins.rs = u(bits(f, 11, 8));"),
    ("addsub Fx/Fy swapped", "ins.rxa = u(bits(f, 7, 4));\n    ins.rya = u(bits(f, 3, 0));",
     "ins.rya = u(bits(f, 7, 4));\n    ins.rxa = u(bits(f, 3, 0));"),
    ("mul+dual selector 10 (fixed)", "bits(f, 21, 20) == 0b11", "bits(f, 21, 20) == 0b10"),
    ("mf_mul_add opcode 011010 (FLOAT)", "bits(f, 21, 16) == 0b01'1000", "bits(f, 21, 16) == 0b01'1010"),
    ("mf add/sub ops swapped", "ins.op = Op::mf_mul_add;", "ins.op = Op::mf_mul_sub;"),
    ("mf_mul_sub accepts 011011 (FIX)", "bits(f, 21, 16) == 0b01'1001", "(bits(f, 21, 16) | 2) == 0b01'1011"),
    ("rs field 18-16", "ins.rs = u(bits(f, 19, 16));", "ins.rs = u(bits(f, 18, 16));"),
    ("rn==ra allowed", "if (ins.rn == ins.ra) return true;", ""),
    ("rs==rn allowed", "(ins.rs == ins.rn || ins.rs == ins.ra)", "(ins.rs == ins.ra)"),
    ("rs==ra allowed", "(ins.rs == ins.rn || ins.rs == ins.ra)", "(ins.rs == ins.rn)"),
    ("FM/FA swapped", "ins.rn = u(bits(f, 15, 12));\n  ins.ra = u(bits(f, 11, 8));",
     "ins.ra = u(bits(f, 15, 12));\n  ins.rn = u(bits(f, 11, 8));"),
    ("FXM/FYM swapped", "ins.rx = u(bits(f, 7, 6));\n  ins.ry = 4 + u(bits(f, 5, 4));",
     "ins.rx = u(bits(f, 5, 4));\n  ins.ry = 4 + u(bits(f, 7, 6));"),
    ("FYM bank base 0", "ins.ry = 4 + u(bits(f, 5, 4));", "ins.ry = u(bits(f, 5, 4));"),
    ("FXA bank base 0", "ins.rxa = 8 + u(bits(f, 3, 2));", "ins.rxa = u(bits(f, 3, 2));"),
    ("FYA bank base 8", "ins.rya = 12 + u(bits(f, 1, 0));", "ins.rya = 8 + u(bits(f, 1, 0));"),
    ("FXM bank base 1", "ins.rx = u(bits(f, 7, 6));", "ins.rx = 1 + u(bits(f, 7, 6)) % 3;"),
    ("jump B ignored", "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)",
     "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)"),
    ("jump LA ignored", "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)",
     "if (bits(w, 39, 39) != 0 || bits(w, 24, 24) != 0)"),
    ("jump CI ignored", "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)",
     "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0)"),
    ("jump blank 25 ignored", "if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;\n  Cond c{};",
     "if (bits(w, 32, 27) != 0) return kUnsupported;\n  Cond c{};"),
    ("jump blank 32-27 ignored", "if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;\n  Cond c{};",
     "if (bits(w, 25, 25) != 0) return kUnsupported;\n  Cond c{};"),
    ("jump cond dropped", "ins.op = Op::jump;\n  ins.cond = c;", "ins.op = Op::jump;"),
    ("jump J polarity", "ins.delayed = bits(w, 26, 26) == 1;", "ins.delayed = bits(w, 26, 26) == 0;"),
    ("jump always delayed (v0.3 rule)", "ins.delayed = bits(w, 26, 26) == 1;", "ins.delayed = true;"),
    ("jump imm 23 bits", "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));\n  ins.delayed",
     "ins.imm = static_cast<std::uint32_t>(bits(w, 22, 0));\n  ins.delayed"),
    ("GT code 19", "case 18: c = Cond::gt;", "case 19: c = Cond::gt;"),
    ("LE decoded as LT", "case 2: c = Cond::le;", "case 2: c = Cond::lt;"),
    ("Type 8 PC-relative accepted", "if (top == 0b0000'0110)", "if ((top | 1) == 0b0000'0111)"),
    ("from_v3 drops cond", "b.cond = static_cast<Cond>(static_cast<int>(a.cond));", ""),
    ("from_v3 drops imm", "b.imm = a.imm;", ""),
    ("from_v3 drops ireg", "b.ireg = a.ireg;", ""),
    ("multifunction routed to v3", "if (type2_mf(word, mf)) return mf;", "if (word == 0 && type2_mf(word, mf)) return mf;"),
    # Not listed: dropping `b.delayed = a.delayed;` in from_v3 is an equivalent
    # mutant, because every Type 8 word is routed to type8_direct first.
]


def run(cmd, cwd, **kw):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def main() -> int:
    repo = Path(__file__).resolve().parents[2]
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="lab-mutants-v4-"))
    tree = work / "src"
    if tree.exists():
        shutil.rmtree(tree)
    files = run(["git", "ls-files", "-co", "--exclude-standard", "-z"], repo, check=True).stdout.split("\0")
    for f in filter(None, files):
        src = repo / f
        if src.is_file():
            (tree / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, tree / f)
    build = work / "build"
    env = dict(os.environ, CC=os.environ.get("CC", "/usr/bin/gcc-13"), CXX=os.environ.get("CXX", "/usr/bin/g++-13"))
    jobs = os.environ.get("LAB_JOBS", "2")
    r = run(["cmake", "-S", str(tree), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release"], work, env=env)
    if r.returncode:
        print(r.stdout)
        return 2
    target = tree / SRC
    original = target.read_text()
    cases = tree / "decoder/cases_v4.tsv"
    exe = build / "decoder/decoder_v4_test"

    def killed() -> str | None:
        b = run(["cmake", "--build", str(build), "--target", "decoder_v4_test", "--parallel", jobs], work, env=env)
        if b.returncode:
            return "build"
        for mode in ("valid", "invalid", "sweep", "v3_equiv"):
            if run([str(exe), mode, str(cases)], work).returncode:
                return mode
        return None

    if killed() is not None:
        print("unmutated decoder fails; aborting")
        return 2
    survivors = 0
    for name, old, new in MUTANTS:
        if original.count(old) != 1:
            print(f"BAD MUTANT {name!r}: pattern occurs {original.count(old)} times")
            survivors += 1
            continue
        target.write_text(original.replace(old, new))
        by = killed()
        print(f"{'killed' if by else 'SURVIVED'}  {name}" + (f"  (by {by})" if by else ""))
        survivors += by is None
    target.write_text(original)
    print(f"{len(MUTANTS) - survivors} of {len(MUTANTS)} mutants killed; workdir {work}")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
