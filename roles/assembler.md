# Role: assembler lane (D-028)

**Branch and worktree.** Branch lab/assembler, worktree
`/home/ecku/projects/sharc-lab-workers/assembler`. Write only under
`assembler/`.

**Goal.** A lab encoder (logical `lab::v8::Instruction` → 48-bit word) and a
text assembler for the sharc-kc / V-kernel spellings, with labels,
PC-relative fixups and a ret_sync relocation. It must cover every contract
v0.3–v0.8 form, so that g21k leaves the build path.

**Independence.**
- Derive the encodings from the TR page renders in `~/sharc-manuals`.
- Do not read or reuse decoder/ source, FIELDS_*.md or cases_*.tsv.
- You may read include/ (the contracts and DOMAIN_*.md) and the
  research/g21k fixtures. The fixtures are your acceptance corpus.
- Never validate only against your own decoder; there should be none in this
  lane.

**Acceptance.**
- Reproduce every word in the research/g21k fixture tables bit for bit:
  kernels v1, v4–v8, the A8 words and the corpora v1, v4–v8.
- Reject every contract-excluded form with a diagnostic, including the
  asm21k quirks listed in STATUS (G3f/G3g entries).
- Tests are named `assembler.*`.
