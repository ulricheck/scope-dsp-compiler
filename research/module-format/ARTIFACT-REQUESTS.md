# A5: artifacts the project owner would need to supply

Every request is for material the owner is entitled to share for this analysis. Supply it outside tracked paths (e.g. `reference/` or `private/`, both gitignored), with sha256 and provenance. Nothing here asks for keys, licence files, or help with circumvention. Plain (unscrambled) files are needed precisely because the lab will not decode the protected form.

| id | prio | artifact | purpose | falsifies / unblocks |
|---|---|---|---|---|
| A1 | P1 | One or more **plain (magic 0x521c) module objects** the owner is authorized to share. Best is an example from an official Creamware/Sonic Core DSP-kit or SDK distribution, or a vendor-provided unprotected sample. | First real bytes for the inspector and an independent COFF reader. Verifies the FORMAT.md §1–§8 offsets. | H1, H2, H8; turns DOC-3P rows into OBS |
| A2 | P1 | **Official SDK / DSP-kit documentation**: atom programming guide, `seg_desc` type tables, header files or include macros. Vendor-published or shared with the rights-holder's permission. | Replaces the third-party description with DOC. Resolves the pad-type nibble discrepancy (1/2/5/0xE) and the attribute bits. | H3, H4, H5; S1b vs S1c conflict |
| A3 | P1 | A **module the owner authored** with the official kit, together with its source/assembly listing and build log. The ideal is a trivial gain or pass-through atom. | Ground truth linking source → `seg_sync` words → relocations → `seg_desc`. Directly reusable as an authorized G3/G4 example. | G4 packaging; H2 |
| A4 | P2 | Plain examples (as A1) from **other generations/boards**: Pulsar 1 (`PULS_*`), Scope SRB/Home, XTC/Xite, and an `XG`-variant counterpart if one exists in plain form. | Documents generation differences instead of assuming them. | H7 |
| A5 | P2 | A **written authorization statement** from the owner, or a rights-holder statement, defining which SCOPE files may be analysed and in what form. | Sets the confidentiality boundary. Without it the lab stays at catalog metadata. | scope decision |
| A6 | P2 | **Dated directory listing** (names, sizes, sha256 only) of the STUDIOPC `App/Dsp` folder, produced by the operator. | Explains the 1,098 vs 1,117 gap. Gives the size distribution per extension. | H6 |
| A7 | P3 | **Per-module `seg_desc` export** (numIn/nA/nS, syncCycles, asyncCycles, flags, output pad types), as an extra field set in the next catalog export. Produced by the operator with the existing daemon. | Correlates asyncCycles and output pad types, which the current export omits. | H2, H8 |
| A8 | P3 | **Before/after `baseline-status` snapshots** for one load/unload of a single known module on an empty DSP. | Confirms the per-instance vs per-class memory accounting of FORMAT.md §6 by OBS. | §3.1 per-instance PM row |

Not requested and not to be supplied:
- scrambling keys or algorithms;
- `.v5` licence/key files;
- board serials;
- decoded copies of protected files;
- vendor installers;
- third-party decompilations.
