# reference-models — licence (D-037)

Copyright (C) 2026 Ulrich Eck and the SHARC Lab contributors.

Everything in this directory is licensed under the GNU General Public License, version 3 or (at your option)
any later version (SPDX: `GPL-3.0-or-later`). The full text is in `COPYING` in this directory.

- **Why GPL-3.0 here:** the `vcvref` models reproduce the behaviour of VCV Fundamental modules and follow
  their structure and constant names.
  - VCV Fundamental is © VCV, GPL-3.0-or-later. The source studied was github.com/VCVRack/Fundamental at
    ce3326407eb49ba188509b07912d58772b22e284, and VCV Rack v2.6.6 (research/vcv/REPORT.md §0).
  - No VCV source line, graphic or logo is included (PUBLICATION-AUDIT.md, F1).
  - Out of caution, the directory is treated as a derivative work.
- **Trademark:** VCV and the VCV module names are VCV's. SHARC Lab is not affiliated with VCV.
- **Combining:** the rest of SHARC Lab is GPL-2.0-or-later (../NOTICE.md). Code that imports `vcvref`
  (mismatch/, experimental/llvm-sharc/tools/check_refmodel.py) is used together with it under GPL-3.0-or-later.
