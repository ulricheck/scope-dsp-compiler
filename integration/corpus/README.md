# Corpus survey tooling (D-041)

Measures how much of the owner's local Scope module code the lab contract covers. The tool is in the repository;
the corpus and everything derived from it stay outside it (`$LAB_CORPUS`, default `../sharc-lab-external/corpus`).

```
python3 -B -I integration/corpus/corpus.py ingest SOURCE...    # zip, Inno Setup .exe (needs innoextract), or dir
python3 -B -I integration/corpus/corpus.py decode --sc-decode <snd-pulsar fork 739a2a6>/tools/sc_decode.py
python3 -B -I integration/corpus/corpus.py survey --decode-bin build/integration/integration_corpus_decode
```

- **ingest** copies `.dsp/.ol/.21k/.doj` files to `raw/<sha256>` and records origin and member name as data.
- **decode** writes `plain/<sha256>.coff` for plain and SC/XG files via the pinned upstream descrambler. A module
  with a `seg_id` section (licence-gated) is deleted at once and listed as `licensed`. No licence material is used.
- **survey** reads every PM section with the lab reader (`module/writer/read_module.py`), classifies each word by
  TR instruction type (Appendix A opcode figures) and decodes it with `lab::v12::decode`. Output:
  `survey/modules.tsv`, `survey/words.tsv`, `survey/summary.tsv`, `survey/summary.md`.

The headline counts `seg_sync` and `seg_asyn`, the code the DSP OS runs. Figures are OBS-local and are not committed
without an owner decision. Test: `integration.corpus.tools` (synthetic inputs only).
