#!/usr/bin/env python3
"""Mutation-sensitivity check for lab::v6::decode (manual; not a CTest, it rebuilds once per mutant).

Usage: python3 decoder/tests/mutants_v6.py [WORKDIR]

Copies the tracked and untracked-but-not-ignored files of this checkout into
WORKDIR (default: a new temporary directory), configures one Release build there
with GCC 13, and for each mutant below rewrites decoder/src/decode_v6.cpp,
rebuilds decoder_v6_test and runs the four decoder.v6.* modes against
cases_v6.tsv (fast modes first). A mutant is killed if any mode fails. Exit
status 1 if any mutant survives. Offline; touches nothing outside WORKDIR.
Build parallelism: LAB_JOBS.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = "decoder/src/decode_v6.cpp"

# (name, exact text, replacement). Each text must occur exactly once.
MUTANTS = [
    # Type 8 calls
    ("call rejected (B ignored -> jump)", "const bool call = bits(w, 39, 39) == 1;", "const bool call = false;"),
    ("call ops swapped", "ins.op = call ? (pcrel ? Op::call_pc : Op::call)", "ins.op = call ? (pcrel ? Op::call : Op::call_pc)"),
    ("call A ignored", "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0) return kUnsupported;\n  if (bits(w, 32, 27)",
     "if ((bits(w, 38, 38) != 0 && bits(w, 39, 39) == 0) || bits(w, 24, 24) != 0) return kUnsupported;\n  if (bits(w, 32, 27)"),
    ("call CI ignored", "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0) return kUnsupported;\n  if (bits(w, 32, 27)",
     "if (bits(w, 38, 38) != 0 || (bits(w, 24, 24) != 0 && bits(w, 39, 39) == 0)) return kUnsupported;\n  if (bits(w, 32, 27)"),
    ("type8 blank 25 ignored", "if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;",
     "if (bits(w, 32, 27) != 0) return kUnsupported;"),
    ("type8 cond ignored for calls", "if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;\n  const bool call",
     "if (!cond_of(bits(w, 37, 33), c) && bits(w, 39, 39) == 0) return kUnsupported;\n  const bool call"),
    ("type8 J polarity", "ins.delayed = bits(w, 26, 26) == 1;\n  return {Error::ok, ins};",
     "ins.delayed = bits(w, 26, 26) == 0;\n  return {Error::ok, ins};"),
    # Type 9 PC-relative
    ("type9 rejected", "case 0b0000'1001: return type9_pcrel(word);",
     "case 0b0000'1001: if (word == 0) return type9_pcrel(word); return kUnsupported;"),
    ("type9 indirect accepted", "case 0b0000'1001: return type9_pcrel(word);",
     "case 0b0000'1001: case 0b0000'1000: return type9_pcrel(word);"),
    ("type9 B ignored", "bits(w, 39, 39) == 1 ? Op::call_pc6 : Op::jump_pc6", "Op::jump_pc6"),
    ("type9 B inverted", "bits(w, 39, 39) == 1 ? Op::call_pc6 : Op::jump_pc6", "bits(w, 39, 39) == 0 ? Op::call_pc6 : Op::jump_pc6"),
    ("type9 A ignored", "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  Decoded d",
     "if (bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  Decoded d"),
    ("type9 CI ignored", "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  Decoded d",
     "if (bits(w, 38, 38) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  Decoded d"),
    ("type9 blank 23 ignored", "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  Decoded d",
     "if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0) return kUnsupported;\n  Decoded d"),
    ("RELADDR6 at 31-26", "d.instruction->imm = static_cast<std::uint32_t>(bits(w, 32, 27));",
     "d.instruction->imm = static_cast<std::uint32_t>(bits(w, 31, 26));"),
    ("RELADDR6 5 bits", "d.instruction->imm = static_cast<std::uint32_t>(bits(w, 32, 27));",
     "d.instruction->imm = static_cast<std::uint32_t>(bits(w, 31, 27));"),
    ("RELADDR6 sign-extended", "d.instruction->imm = static_cast<std::uint32_t>(bits(w, 32, 27));",
     "d.instruction->imm = static_cast<std::uint32_t>(bits(w, 32, 27) | (bits(w, 32, 32) ? 0xffffffc0u : 0u));"),
    # Type 11
    ("type11 rejected", "case 0b0000'1010: return type11_rts(word);",
     "case 0b0000'1010: if (word == 0) return type11_rts(word); return kUnsupported;"),
    ("RTI accepted as rts", "case 0b0000'1010: return type11_rts(word);",
     "case 0b0000'1010: case 0b0000'1011: return type11_rts(word);"),
    ("type11 LR ignored", "if (bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  return branch_compute(w, Op::rts);",
     "if (bits(w, 23, 23) != 0) return kUnsupported;\n  return branch_compute(w, Op::rts);"),
    ("type11 blank 23 ignored", "if (bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;\n  return branch_compute(w, Op::rts);",
     "if (bits(w, 24, 24) != 0) return kUnsupported;\n  return branch_compute(w, Op::rts);"),
    ("type11 blank 39-38 ignored", "if (bits(w, 39, 38) != 0 || bits(w, 32, 27) != 0) return kUnsupported;",
     "if (bits(w, 32, 27) != 0) return kUnsupported;"),
    ("type11 blank 32-27 ignored", "if (bits(w, 39, 38) != 0 || bits(w, 32, 27) != 0) return kUnsupported;",
     "if (bits(w, 39, 38) != 0) return kUnsupported;"),
    ("type11 blank 32 only checked as 31-27", "if (bits(w, 39, 38) != 0 || bits(w, 32, 27) != 0) return kUnsupported;",
     "if (bits(w, 39, 38) != 0 || bits(w, 31, 27) != 0) return kUnsupported;"),
    # Shared branch-with-compute tail
    ("bc cond ignored", "if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;\n  Instruction ins{};\n  const std::uint64_t f",
     "cond_of(bits(w, 37, 33), c);\n  Instruction ins{};\n  const std::uint64_t f"),
    ("bc J polarity", "ins.delayed = bits(w, 26, 26) == 1;\n  ins.else_compute", "ins.delayed = bits(w, 26, 26) == 0;\n  ins.else_compute"),
    ("bc E from bit 24", "ins.else_compute = bits(w, 25, 25) == 1;", "ins.else_compute = bits(w, 24, 24) == 1;"),
    ("bc cond dropped", "ins.op = op;\n  ins.cond = c;", "ins.op = op;"),
    ("ELSE with TRUE allowed", "if (c == Cond::always || ins.cop == Op::nop) return kUnsupported;",
     "if (ins.cop == Op::nop) return kUnsupported;"),
    ("ELSE with nop allowed", "if (c == Cond::always || ins.cop == Op::nop) return kUnsupported;",
     "if (c == Cond::always) return kUnsupported;"),
    ("cond + parallel compute allowed", "} else if (ins.cop != Op::nop && c != Cond::always) {",
     "} else if (false) {"),
    ("cond + parallel rejected for nop too", "} else if (ins.cop != Op::nop && c != Cond::always) {",
     "} else if (c != Cond::always) {"),
    ("zero compute field rejected", "if (f != 0) {\n    // The same field", "if (true) {\n    // The same field"),
    ("synthesized Type 2 uses a COND outside the set",
     "(std::uint64_t{31} << 33) | f;", "(std::uint64_t{3} << 33) | f;"),
    ("synthesized Type 2 not Type 2 (Type 9 selector)",
     "(std::uint64_t{0b0000'0001} << 40)", "(std::uint64_t{0b0000'1001} << 40)"),
    ("compute field 22-1", "const std::uint64_t f = bits(w, 22, 0);", "const std::uint64_t f = bits(w, 22, 1) << 1;"),
    ("unsupported compute accepted", "if (d.error != lab::v5::Error::ok || !d.instruction) return kUnsupported;\n    ins = from_v5_ins(*d.instruction);",
     "if (d.error == lab::v5::Error::ok && d.instruction) ins = from_v5_ins(*d.instruction);"),
    ("cop not recorded", "ins.cop = ins.op;", ""),
    ("compute registers dropped", "ins = from_v5_ins(*d.instruction);", "ins.op = from_v5_ins(*d.instruction).op;"),
    # Conditions
    ("GT code 19", "case 18: c = Cond::gt;", "case 19: c = Cond::gt;"),
    ("NE decoded as EQ", "case 16: c = Cond::ne;", "case 16: c = Cond::eq;"),
    # v0.5 pass-through
    ("from_v5 drops cond", "b.cond = static_cast<Cond>(static_cast<int>(a.cond));", ""),
    ("from_v5 drops imm", "b.imm = a.imm;", ""),
    ("from_v5 drops ireg", "b.ireg = a.ireg;", ""),
    ("from_v5 drops rs", "b.rs = a.rs;", ""),
    ("from_v5 drops rya", "b.rya = a.rya;", ""),
    # Not listed (equivalent):
    #  - from_v5 dropping `delayed`: every Type 8 word is decoded locally and
    #    branch_compute overwrites `delayed`;
    #  - the synthesized Type 2 word using another in-set COND (e.g. EQ): its
    #    cond is overwritten by the branch's COND;
    #  - reading the compute field as 23-0: bit 23 is rejected before
    #    branch_compute in both Type 9 and Type 11.
]

def run(cmd, cwd, **kw):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def main() -> int:
    repo = Path(__file__).resolve().parents[2]
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="lab-mutants-v6-"))
    tree = work / "src"
    if tree.exists():
        shutil.rmtree(tree)
    files = run(["git", "ls-files", "-co", "--exclude-standard", "-z"], repo, check=True).stdout.split("\0")
    for f in filter(None, files):
        src = repo / f
        if src.is_file():
            (tree / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, tree / f)  # fresh mtimes: a reused WORKDIR must rebuild
    build = work / "build"
    env = dict(os.environ, CC=os.environ.get("CC", "/usr/bin/gcc-13"), CXX=os.environ.get("CXX", "/usr/bin/g++-13"))
    jobs = os.environ.get("LAB_JOBS", "2")
    r = run(["cmake", "-S", str(tree), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release"], work, env=env)
    if r.returncode:
        print(r.stdout)
        return 2
    target = tree / SRC
    original = target.read_text()
    cases = tree / "decoder/cases_v6.tsv"
    exe = build / "decoder/decoder_v6_test"

    def killed() -> str | None:
        b = run(["cmake", "--build", str(build), "--target", "decoder_v6_test", "--parallel", jobs], work, env=env)
        if b.returncode:
            return "build"
        for mode in ("valid", "invalid", "sweep", "v5_equiv"):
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
