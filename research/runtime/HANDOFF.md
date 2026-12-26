# A6 runtime — HANDOFF

- **Base commit:** `aad6c51`. Branch: `lab/runtime`.
- **Paths changed:** `research/runtime/{REPORT,ARCHITECTURE,OPEN-QUESTIONS,HANDOFF}.md`. Nothing else changed.

## Commands
```bash
# read-only upstream study (scratch dir outside the worktree; nothing built, installed or executed from it)
git clone https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver.git <scratch>/driver/repo
git -C <scratch>/driver/repo checkout ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd
git -C <scratch>/driver/repo diff --stat v0.6.1 HEAD
gh api repos/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver/releases   # release dates and asset names
(cd ~/sharc-manuals && sha256sum -c <worktree>/manuals.sha256)      # all 5 OK
pdftotext -layout <manual>.pdf -   # text search: 'link port' = 0 hits in 21065L UM and TR
# branch test
LAB_JOBS=2 bash scripts/test.sh
```

## Results
- `scripts/test.sh`: 2/2 passed (contract, vectors). No CTest was added: this lane is documentation-only.
- All 5 manuals match `manuals.sha256`.

## Evidence
Every claim in REPORT.md is tagged DOC-UP (upstream at pinned commit `ff06f21`, which is `v0.6.1` plus metadata only),
DOC-ADI (hashed manual page), OBS (private export, by sha256 only, no content copied) or HYP (with a falsifying
experiment). There is no TEST-class claim.

Correlation with OBS-S/OBS-A:
- budget 937 = 60 MHz/48 kHz × 0.75 (a pulsard heuristic);
- the module-to-DSP placement matches the fixed-DSP flags;
- the free PM/DM figures fit inside the documented heaps.

## Uncertainty
- Everything about the DSP OS, the board ASIC and the vendor DLLs is secondary reverse-engineering. Upstream
  marks parts of it [L].
- The chip identity (21065L) is not verified from markings.
- The SCOPE SDK information is a secondary press item; the page itself returned 403.

## Blockers
None for this lane. Path C hardware validation is policy-blocked for agents and needs the operator.
Q10 (reuse and provenance of upstream code and RE notes) needs a coordinator decision.

## Next check
1. Coordinator decides Q10.
2. The decoder lane confirms the encodings of the `DM(imm32,I7)` type-15 forms (0xAE/0xAF) against ADI-TR (Q13).
3. Specify the D1 COFF writer and the D5 offline link-equivalence test with synthetic OS symbol tables. Never use
   vendor images in the repo.
