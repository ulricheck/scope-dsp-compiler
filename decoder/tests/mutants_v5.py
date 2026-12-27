#!/usr/bin/env python3
"""Mutation-sensitivity check for lab::v5::decode (manual; not a CTest, it rebuilds once per mutant).

Usage: python3 decoder/tests/mutants_v5.py [WORKDIR]

Copies the tracked and untracked-but-not-ignored files of this checkout into
WORKDIR (default: a new temporary directory), configures one build there with
GCC 13, and for each mutant below rewrites decoder/src/decode_v5.cpp, rebuilds
decoder_v5_test and runs the four decoder.v5.* modes against cases_v5.tsv.
A mutant is killed if any mode fails. Exit status 1 if any mutant survives.
Offline; touches nothing outside WORKDIR. Build parallelism: LAB_JOBS.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = "decoder/src/decode_v5.cpp"

# (name, exact text, replacement). Each text must occur exactly once.
MUTANTS = [
    # multifunction (D-023 destination rule and the unchanged field decoding)
    ("mf blank bits ignored", "if (bits(w, 39, 38) != 0 || bits(w, 32, 23) != 0) return true;", ""),
    ("mf cond ignored", "if (!cond_of(bits(w, 37, 33), c)) return true;\n  Instruction ins{};",
     "cond_of(bits(w, 37, 33), c);\n  Instruction ins{};"),
    ("v0.4 rule rn==ra rejected", "  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;",
     "  if (ins.rn == ins.ra) return true;\n  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;"),
    ("v0.4 rule rn==rs rejected", "  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;",
     "  if (ins.op == Op::mf_mul_addsub && (ins.rs == ins.ra || ins.rs == ins.rn)) return true;"),
    ("rn==ra rejected for mf_mul_sub only", "  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;",
     "  if (ins.op == Op::mf_mul_sub && ins.rn == ins.ra) return true;\n"
     "  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;"),
    ("mf_mul_addsub ra==rs allowed", "  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;", ""),
    ("addsub_f32 ra==rs allowed", "if (ins.ra == ins.rs) return true;", ""),
    ("dual add/sub selector 0111 (fixed)", "bits(f, 21, 16) == 0b00'1111", "bits(f, 21, 16) == 0b00'0111"),
    ("mul+dual selector 10 (fixed)", "bits(f, 21, 20) == 0b11", "bits(f, 21, 20) == 0b10"),
    ("mf add/sub ops swapped", "ins.op = Op::mf_mul_add;", "ins.op = Op::mf_mul_sub;"),
    ("rs field 18-16", "ins.rs = u(bits(f, 19, 16));", "ins.rs = u(bits(f, 18, 16));"),
    ("FM/FA swapped", "ins.rn = u(bits(f, 15, 12));\n  ins.ra = u(bits(f, 11, 8));",
     "ins.ra = u(bits(f, 15, 12));\n  ins.rn = u(bits(f, 11, 8));"),
    ("FYA bank base 8", "ins.rya = 12 + u(bits(f, 1, 0));", "ins.rya = 8 + u(bits(f, 1, 0));"),
    ("multifunction routed to v4", "if (type2_mf(word, mf)) return mf;", "if (word == 0 && type2_mf(word, mf)) return mf;"),
    # Type 8 (direct and PC-relative)
    ("PC-relative rejected", "if (top == 0b0000'0111) return type8(word, true);", ""),
    ("PC-relative decoded as jump", "ins.op = pcrel ? Op::jump_pc : Op::jump;", "ins.op = pcrel ? Op::jump : Op::jump;"),
    ("direct decoded as jump_pc", "ins.op = pcrel ? Op::jump_pc : Op::jump;", "ins.op = pcrel ? Op::jump_pc : Op::jump_pc;"),
    ("Type 9 PC-relative accepted", "if (top == 0b0000'0111) return", "if (top == 0b0000'0111 || top == 0b0000'1001) return"),
    ("RELADDR sign-extended", "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));",
     "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0) | (pcrel && bits(w, 23, 23) ? 0xff000000u : 0u));"),
    ("RELADDR 23 bits", "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));",
     "ins.imm = static_cast<std::uint32_t>(bits(w, pcrel ? 22 : 23, 0));"),
    ("jump B ignored", "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)",
     "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)"),
    ("jump_pc LA ignored", "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)",
     "if (bits(w, 39, 39) != 0 || (!pcrel && bits(w, 38, 38) != 0) || bits(w, 24, 24) != 0)"),
    ("jump_pc CI ignored", "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0)",
     "if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || (!pcrel && bits(w, 24, 24) != 0))"),
    ("jump_pc blank 25 ignored", "if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;",
     "if (bits(w, 32, 27) != 0 || (!pcrel && bits(w, 25, 25) != 0)) return kUnsupported;"),
    ("jump_pc blank 32-27 ignored", "if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;",
     "if ((!pcrel && bits(w, 32, 27) != 0) || bits(w, 25, 25) != 0) return kUnsupported;"),
    ("jump_pc cond ignored", "if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;",
     "if (!cond_of(bits(w, 37, 33), c) && !pcrel) return kUnsupported;"),
    ("jump cond dropped", "ins.op = pcrel ? Op::jump_pc : Op::jump;\n  ins.cond = c;", "ins.op = pcrel ? Op::jump_pc : Op::jump;"),
    ("jump J polarity", "ins.delayed = bits(w, 26, 26) == 1;", "ins.delayed = bits(w, 26, 26) == 0;"),
    ("jump_pc always delayed", "ins.delayed = bits(w, 26, 26) == 1;", "ins.delayed = pcrel || bits(w, 26, 26) == 1;"),
    ("GT code 19", "case 18: c = Cond::gt;", "case 19: c = Cond::gt;"),
    ("LE decoded as LT", "case 2: c = Cond::le;", "case 2: c = Cond::lt;"),
    # v0.4 pass-through
    ("from_v4 drops cond", "b.cond = static_cast<Cond>(static_cast<int>(a.cond));", ""),
    ("from_v4 drops imm", "b.imm = a.imm;", ""),
    ("from_v4 drops ireg", "b.ireg = a.ireg;", ""),
    ("from_v4 drops rn", "b.rn = a.rn;", ""),
    # Not listed (equivalent): dropping ra/rs/rxa/rya/delayed in from_v4, because
    # every multifunction and Type 8 word is decoded locally before from_v4.
]


def run(cmd, cwd, **kw):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def main() -> int:
    repo = Path(__file__).resolve().parents[2]
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="lab-mutants-v5-"))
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
    cases = tree / "decoder/cases_v5.tsv"
    exe = build / "decoder/decoder_v5_test"

    def killed() -> str | None:
        b = run(["cmake", "--build", str(build), "--target", "decoder_v5_test", "--parallel", jobs], work, env=env)
        if b.returncode:
            return "build"
        for mode in ("valid", "invalid", "sweep", "v4_equiv"):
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
