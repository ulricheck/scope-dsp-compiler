# SHARC Lab | Ubuntu 24.04 parallel development kit

> **For outside readers.** SHARC Lab is an offline toolkit for writing and checking original DSP code for
> ADSP-21065L-based Creamware/Sonic Core Pulsar and Scope cards, for use with the open-source snd-pulsar
> Linux driver. It contains an instruction decoder, an executable machine model, an independent oracle, an
> assembler, a `.dsp` module writer, and a studio kit that runs measurements on real cards through
> snd-pulsar. Start with `SPEC.md` (goals and evidence classes), `include/lab/` (the binding ISA contracts),
> `module/` (packaging and loading), `integration/studio_kit/` (hardware runs) and `HARDWARE-VALIDATION.md`
> (what was measured on the card). Files such as `AGENTS.md`, `roles/` and the `HANDOFF.md` files describe
> the multi-agent workflow the project was built with. Licence: GPL-2.0-or-later (`NOTICE.md`).


Revision 1.0 · 26 December 2026 · companion to VCV on SCOPE

**Mission.** Explain differences between desired Rack behavior and SCOPE results, develop independent mathematical references, then implement a tested ADSP-21065L instruction subset. Work entirely off the studio machine. The included code is a scaffold with tests. No emulator, decoder or hardware client is implemented here.

## 1. Server bootstrap

Use a normal development account and a new private directory on local storage. Do not extract into an existing source tree. Internet is needed for system packages or optional reference research only. On a stock Ubuntu 24.04 server, install missing dependencies as appropriate.

~~~bash
sudo apt update
sudo apt install build-essential cmake ninja-build git python3 python3-venv unzip
umask 077
mkdir -p "$HOME/projects"
cd "$HOME/projects"
unzip "$HOME/Downloads/SHARC-Lab-Ubuntu24-v1.zip"
cd sharc-lab
sha256sum -c SHA256SUMS
python3 scripts/check.py --reference reference
LAB_JOBS=2 bash scripts/test.sh
~~~

On Debian 13, `bash scripts/install_deps_debian13.sh --dry-run` lists the packages (including LLVM 18 for sharc-kc), and running it without `--dry-run` installs them with apt. The gate proves GCC 13 and LLVM 18.1.3 only; run `bash scripts/test.sh` there before trusting sharc-kc output.

First command group assumes the ZIP is in Downloads. The CMake default generator is sufficient. Confirm Git identity is configured before the first local commit. The following creates a private local repository with no remote. Only run this part once.

~~~bash
git init -b main
git add .gitignore AGENTS.md README.md SPEC.md STATUS.md START.md CMakeLists.txt manuals.sha256 include fixtures roles scripts tests
git diff --cached --stat
git commit -m 'Freeze SHARC Lab v0.1 contracts and synthetic fixtures'
bash scripts/worktrees.sh
~~~

The worktree helper creates branches and directories only. Launch your coding agent in each directory with the corresponding prompt in START.md. If the coordinator supports delegated workers, use that instead of parallel manual launches. Never launch both sets. No model subscription is configured here.

|Session|Working directory relative to ~/projects|Owns|
|---|---|---|
|Coordinator|sharc-lab|Contracts, integration, status, acceptance|
|Instruction decoder|sharc-lab-workers/decoder|decoder/|
|Execution semantics|sharc-lab-workers/machine|machine/|
|Independent numerical reference|sharc-lab-workers/oracle|oracle/|

Reference exports remain only in the main folder. None are required for worker builds. The coordinator can run offline characterization planning against the private data. Workers use synthetic fixtures. For future snapshots use separate dated directories.

## 2. Inputs

Included: three private STUDIOPC JSON exports, earlier catalog review, 39-row Rack mapping, role briefs, compiler-independent contract, original vectors and bootstrap scripts. The snapshot is dated 24 December. It may predate current VCV implementation work. Treat it as historical. No information about the server's actual CPU, memory, GPUs or agent quota was assumed.

**Recommended for the decoder and machine lanes:** make the ADSP-21065L Technical Reference and User's Manual available read-only, preferably outside the checkout. The three VisualDSP++ manuals are optional for later work. The two TR/UM files are named 37*.pdf and the three VisualDSP++ manuals 50_*.pdf. Put the five files flat in ~/sharc-manuals if authorized. Check from the main checkout:

~~~bash
export LAB_MANUALS="$HOME/sharc-manuals"
(cd "$LAB_MANUALS" && sha256sum -c "$HOME/projects/sharc-lab/manuals.sha256")
~~~

If only the two processor manuals are present, filter the manifest with grep '  37' before piping it to sha256sum -c -. Export LAB_MANUALS per session. Optional poppler-utils supplies pdftotext. Manuals are not bundled. If unavailable, proceed with host tests and explicitly block encoding or numerical claims that require documentation.

## 3. Operations

SHA256SUMS covers the initial unpacked kit, including ignored private reference files. Verify it before editing. The Git worktrees intentionally omit that manifest and the reference directory. The older STUDIOPC report refers to tables from its separate analysis kit. Here the included fundamental.csv and raw exports suffice. Do not commit any vendor or studio material. No GPU, ALSA interface, paid VisualDSP++ licence, Rack installation or STUDIOPC credentials are needed.

## Licence

SHARC Lab is free software under the GNU General Public License, version 2 or (at your option) any later
version (`GPL-2.0-or-later`, D-035). See `COPYING` for the licence text, and `NOTICE.md` for trademarks,
the material this repository deliberately excludes, and the sources of third-party facts. It is not
affiliated with Analog Devices, Creamware or Sonic Core.
