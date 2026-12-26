# Risk register (coordinator-owned)

L = likelihood, I = impact (H/M/L). Each risk has a mitigation and a trigger to
revisit.

| ID | Risk | L | I | Mitigation | Trigger |
|---|---|---|---|---|---|
| K1 | **The DSP is not an ADSP-21065L, or the clock differs.** Every encoding, memory-map and timing claim would then shift. | M | H | Keep it a working hypothesis. Request chip identity (R3). Do not use 21060/2146x tools as 21065L truth (A4). | R3 supplied |
| K2 | **The documentation is consistent but the chip behaves otherwise.** MAME, asm21k, the decoder and the coordinator review all trace back to ADI manuals. | M | M | Label agreement as DOC consistency, not OBS. Get simulator or hardware traces (R14). | first OBS |
| K3 | **The lab decoder rejects words the hardware executes** (unspecified bits, D-004). G3 lifting of real code could then wrongly mark paths "unsupported". | H | M | Revisit D-004 before G3. Add an "ignored-bits" decode mode with a separate diagnostic. | G3 start |
| K4 | **The numeric projection differs from the hardware**: 40-bit registers, RND32, denormal flush, NaN form, flags. | H | M | The domain is restricted on purpose (D-005). Model mode bits explicitly in G3. Trace check via R14. | G3 numeric ops |
| K5 | **Provenance and licence contamination.** The upstream snd-pulsar notes come from reverse engineering. MAME is GPL as a whole and parts are BSD-3. asm21k carries mixed ADI notices. | M | H | Upstream reuse is allowed by the owner (D-010), and GPL-2.0 obligations apply to anything that incorporates it. MAME and asm21k stay external tools. No third-party code goes into the decoder, interpreter or oracle, which keeps them independent. | before distribution |
| K6 | **No supported custom-module path.** Path C rests on an unsupported loader path. The OS symbol values exist only in proprietary OS images (A6 D3). | H | H | Keep paths A and B independent of C. Make "plain 0x521c no-op module loads" the cheapest go/no-go operator trial (A6 Q2). | operator trial |
| K7 | **Protected content.** SC/XG scrambling, S3 containers and `.v5` licences. | M | H | Recognise them by magic only. A test fails if a descrambler is added (A5). Use plain or owner-authored files only (R4/R5). | any new file corpus |
| K8 | **Validating against our own encoder.** | L | H | Keep the hand-derived TSV, the coordinator's independent review, the external MAME disassembly check, and later asm21k (R10). | every new op |
| K9 | **Toolchain drift.** The system GCC 10.5 is used by mistake. | L | M | Configure-time guard (D-001). `scripts/g2.sh` checks the compiler in CMakeCache. | — |
| K10 | **Shared-server interference.** Other users' load is present and swap is fully used. | L | L | Builds are tiny (163 MB RSS). LAB_JOBS ≤ 8. No GPUs. | swapping or throttling |
| K11 | **Metadata over-interpretation.** Catalog matches mostly show internal consistency, since the exporter probably shares the parser (A5 H1). | M | M | Label as OBS-cat. Each hypothesis has a falsifying experiment. | R4/R13 |
| K12 | **The behavioural mismatch is solved by mapping and never needs an ISA.** This is a good outcome, but G3 effort would then be wasted. | M | L | SPEC: prioritise the behavioural result. Gate G3 on R2/R8. | R8 |
