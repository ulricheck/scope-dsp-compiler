#!/usr/bin/env python3
"""Mutation-sensitivity check for lab::v7::decode (manual; not a CTest, it rebuilds once per mutant).

Usage: python3 decoder/tests/mutants_v7.py [WORKDIR]

Copies the tracked and untracked-but-not-ignored files of this checkout into
WORKDIR (default: a new temporary directory), configures one Release build there
with GCC 13, and for each mutant below rewrites decoder/src/decode_v7.cpp,
rebuilds decoder_v7_test and runs the four decoder.v7.* modes against
cases_v7.tsv (fast modes first). A mutant is killed if any mode fails. Exit
status 1 if any mutant survives. Offline; touches nothing outside WORKDIR.
Build parallelism: LAB_JOBS.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = "decoder/src/decode_v7.cpp"

# (name, exact text, replacement). Each text must occur exactly once.
MUTANTS = [
    # dispatch
    ("type12 imm rejected", "case 0b0000'1100: return type12_imm(word);",
     "case 0b0000'1100: if (word == 0) return type12_imm(word); return {Error::unsupported, std::nullopt};"),
    ("type12 ureg rejected", "case 0b0000'1101: return type12_ureg(word);",
     "case 0b0000'1101: if (word == 0) return type12_ureg(word); return {Error::unsupported, std::nullopt};"),
    ("type13 accepted as ureg", "case 0b0000'1101: return type12_ureg(word);",
     "case 0b0000'1101: case 0b0000'1110: return type12_ureg(word);"),
    ("type13 accepted as imm", "case 0b0000'1100: return type12_imm(word);",
     "case 0b0000'1100: case 0b0000'1110: return type12_imm(word);"),
    ("selectors swapped", "case 0b0000'1100: return type12_imm(word);\n    case 0b0000'1101: return type12_ureg(word);",
     "case 0b0000'1101: return type12_imm(word);\n    case 0b0000'1100: return type12_ureg(word);"),
    ("bad_word check dropped", "if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};", ""),
    # immediate form
    ("DATA 15 bits", "ins.count = static_cast<std::uint32_t>(bits(w, 39, 24));",
     "ins.count = static_cast<std::uint32_t>(bits(w, 38, 24));"),
    ("DATA at 40-25", "ins.count = static_cast<std::uint32_t>(bits(w, 39, 24));",
     "ins.count = static_cast<std::uint32_t>(bits(w, 40, 25));"),
    ("DATA into imm", "ins.count = static_cast<std::uint32_t>(bits(w, 39, 24));\n  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));\n  return {Error::ok, ins};\n}\n\n// Type 12 ureg",
     "ins.count = static_cast<std::uint32_t>(bits(w, 23, 0));\n  ins.imm = static_cast<std::uint32_t>(bits(w, 39, 24));\n  return {Error::ok, ins};\n}\n\n// Type 12 ureg"),
    ("imm count 0 rejected", "ins.op = Op::do_lce;\n",
     "ins.op = Op::do_lce;\n  if (bits(w, 39, 24) == 0) return {Error::unsupported, std::nullopt};\n"),
    ("imm RELADDR 23 bits", "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));\n  return {Error::ok, ins};\n}\n\n// Type 12 ureg",
     "ins.imm = static_cast<std::uint32_t>(bits(w, 22, 0));\n  return {Error::ok, ins};\n}\n\n// Type 12 ureg"),
    ("imm RELADDR sign-extended", "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));\n  return {Error::ok, ins};\n}\n\n// Type 12 ureg",
     "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0) | (bits(w, 23, 23) ? 0xff000000u : 0u));\n  return {Error::ok, ins};\n}\n\n// Type 12 ureg"),
    ("imm RELADDR 0 rejected", "ins.op = Op::do_lce;\n",
     "ins.op = Op::do_lce;\n  if (bits(w, 23, 0) == 0) return {Error::unsupported, std::nullopt};\n"),
    ("imm op is do_lce_r", "ins.op = Op::do_lce;\n", "ins.op = Op::do_lce_r;\n"),
    # ureg form
    ("ureg blank 31-24 ignored", "if (bits(w, 31, 24) != 0) return {Error::unsupported, std::nullopt};", ""),
    ("ureg blank 31-25 only", "if (bits(w, 31, 24) != 0) return {Error::unsupported, std::nullopt};",
     "if (bits(w, 31, 25) != 0) return {Error::unsupported, std::nullopt};"),
    ("ureg blank 30-24 only", "if (bits(w, 31, 24) != 0) return {Error::unsupported, std::nullopt};",
     "if (bits(w, 30, 24) != 0) return {Error::unsupported, std::nullopt};"),
    ("ureg I regs accepted", "if (ureg > 0x0f) return", "if (ureg > 0x1f) return"),
    ("ureg R15 rejected", "if (ureg > 0x0f) return", "if (ureg > 0x0e) return"),
    ("ureg bits 7-4 ignored", "if (ureg > 0x0f) return {Error::unsupported, std::nullopt};", ""),
    ("ureg bit 7 ignored", "const std::uint64_t ureg = bits(w, 39, 32);", "const std::uint64_t ureg = bits(w, 38, 32);"),
    ("UREG at 38-31", "const std::uint64_t ureg = bits(w, 39, 32);", "const std::uint64_t ureg = bits(w, 38, 31);"),
    ("ureg rx 3 bits", "ins.rx = static_cast<unsigned>(ureg);", "ins.rx = static_cast<unsigned>(ureg & 7);"),
    ("ureg rx dropped", "ins.rx = static_cast<unsigned>(ureg);", ""),
    ("ureg also sets count", "ins.rx = static_cast<unsigned>(ureg);", "ins.rx = static_cast<unsigned>(ureg);\n  ins.count = ins.rx;"),
    ("ureg RELADDR 23 bits", "ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));\n  return {Error::ok, ins};\n}\n\n}  // namespace",
     "ins.imm = static_cast<std::uint32_t>(bits(w, 22, 0));\n  return {Error::ok, ins};\n}\n\n}  // namespace"),
    ("ureg op is do_lce", "ins.op = Op::do_lce_r;\n", "ins.op = Op::do_lce;\n"),
    # from_v6 conversion
    ("from_v6 drops cop", "b.cop = static_cast<Op>(static_cast<int>(a.cop));", ""),
    ("from_v6 drops else", "b.else_compute = a.else_compute;", ""),
    ("from_v6 drops delayed", "b.delayed = a.delayed;", ""),
    ("from_v6 drops cond", "b.cond = static_cast<Cond>(static_cast<int>(a.cond));", ""),
    ("from_v6 drops imm", "b.imm = a.imm;", ""),
    ("from_v6 drops ireg", "b.ireg = a.ireg;", ""),
    ("from_v6 drops rn", "b.rn = a.rn;", ""),
    ("from_v6 drops rx", "b.rx = a.rx;", ""),
    ("from_v6 drops ry", "b.ry = a.ry;", ""),
    ("from_v6 drops ra", "b.ra = a.ra;", ""),
    ("from_v6 drops rs", "b.rs = a.rs;", ""),
    ("from_v6 drops rxa", "b.rxa = a.rxa;", ""),
    ("from_v6 drops rya", "b.rya = a.rya;", ""),
    # Not listed (equivalent):
    #  - from_v6 mapping every error to `unsupported`: decode() returns
    #    bad_word before calling lab::v6::decode, and lab::v6::decode returns
    #    only `unsupported` for words < 2^48 (ran once: survived all four modes).
]

def run(cmd, cwd, **kw):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def main() -> int:
    repo = Path(__file__).resolve().parents[2]
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="lab-mutants-v7-"))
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
    cases = tree / "decoder/cases_v7.tsv"
    exe = build / "decoder/decoder_v7_test"

    def killed() -> str | None:
        b = run(["cmake", "--build", str(build), "--target", "decoder_v7_test", "--parallel", jobs], work, env=env)
        if b.returncode:
            return "build"
        for mode in ("valid", "invalid", "sweep", "v6_equiv"):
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
