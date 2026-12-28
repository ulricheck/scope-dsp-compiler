#!/usr/bin/env bash
# Build the studio kit (D-032: T0/T1/T2 on DSP 3) into build-studio-kit/ and rehearse it offline.
# Needs the read-only clone of the owner's snd-pulsar fork for the pin and the T0 rehearsal:
#   LAB_SNDPULSAR_FORK_DIR=<clone>/tools  (default: ../sharc-lab-external/studio/fork/tools)
# Never contacts the studio PC; the operator copies build-studio-kit/sharc-lab-studio-kit.tar.gz by hand.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
export LAB_SNDPULSAR_FORK_DIR="${LAB_SNDPULSAR_FORK_DIR:-$ROOT/../sharc-lab-external/studio/fork/tools}"
test -f "$LAB_SNDPULSAR_FORK_DIR/pulsar_modules.py" || { echo "fork clone not found: $LAB_SNDPULSAR_FORK_DIR" >&2; exit 1; }
B=build-studio-kit
rm -rf "$B"
CC=${CC:-gcc-13} CXX=${CXX:-g++-13} cmake -S . -B "$B" -DCMAKE_BUILD_TYPE=Release -DLAB_SNDPULSAR_FORK_DIR="$LAB_SNDPULSAR_FORK_DIR" >/dev/null
cmake --build "$B" -j "${LAB_JOBS:-4}" --target lab-asm lab_module_encode integration_v10probe >/dev/null
python3 -B -I integration/studio_kit/build_kit.py "$ROOT" "$B/assembler/lab-asm" "$B/module/lab_module_encode" \
  "$B/integration/integration_v10probe" "$LAB_SNDPULSAR_FORK_DIR" "$B/kit"
cmake --build "$B" -j "${LAB_JOBS:-4}" >/dev/null
(cd "$B" && ctest -R '^integration\.studio_kit\.' --output-on-failure -j "${LAB_JOBS:-4}")
echo "kit: $ROOT/$B/kit/sharc-lab-studio-kit.tar.gz"
sha256sum "$B/kit/sharc-lab-studio-kit.tar.gz"
