#!/usr/bin/env bash
# Build the studio kit (D-032: T0/T1/T2 on DSP 3) into build-studio-kit/ and rehearse it offline.
# Needs the read-only clone of the owner's snd-pulsar fork for the pin and the T0 rehearsal:
#   LAB_SNDPULSAR_FORK_DIR=<clone>  (default: ../sharc-lab-external/studio/fork-f13e583, the kit pin)
# With --t3r6 it builds the T3 round 6 kit (D-049): build-studio-kit/kit/sharc-lab-studio-kit-t3r6.tar.gz.
# With --t3r5 it builds the T3 round 5 kit (D-045): build-studio-kit/kit/sharc-lab-studio-kit-t3r5.tar.gz.
# With --t3r4 it builds the T3 round 4 kit (D-043): build-studio-kit/kit/sharc-lab-studio-kit-t3r4.tar.gz.
# With --t3r3 it builds the T3 round 3 kit (D-040): build-studio-kit/kit/sharc-lab-studio-kit-t3r3.tar.gz.
# With --t3r2 it builds the T3 round 2 kit (D-038): build-studio-kit/kit/sharc-lab-studio-kit-t3r2.tar.gz.
# With --t3 it builds the T3 probe kit (D-036): build-studio-kit/kit/sharc-lab-studio-kit-t3.tar.gz.
# With --t2b it builds the T2b kit (D-033) instead: build-studio-kit/kit/sharc-lab-studio-kit-t2b.tar.gz.
# Never contacts the studio PC; the operator copies the tarball by hand.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
export LAB_SNDPULSAR_FORK_DIR="${LAB_SNDPULSAR_FORK_DIR:-$ROOT/../sharc-lab-external/studio/fork-f13e583}"
test -f "$LAB_SNDPULSAR_FORK_DIR/tools/pulsar_modules.py" || { echo "fork clone not found: $LAB_SNDPULSAR_FORK_DIR" >&2; exit 1; }
T2B=""; T3=""
[[ ${1:-} == --t2b ]] && T2B=1
[[ ${1:-} == --t3 ]] && T3=t3
[[ ${1:-} == --t3r2 ]] && T3=t3r2
[[ ${1:-} == --t3r3 ]] && T3=t3r3
[[ ${1:-} == --t3r4 ]] && T3=t3r4
[[ ${1:-} == --t3r5 ]] && T3=t3r5
[[ ${1:-} == --t3r6 ]] && T3=t3r6
B=build-studio-kit
# Clean rebuild, but keep files someone else put in $B/kit (e.g. a results tarball copied back from STUDIOPC):
# remove the build tree and only the kits and work files this script makes.
if [[ -d "$B" ]]; then
  find "$B" -mindepth 1 -maxdepth 1 ! -name kit -exec rm -rf {} +
  rm -rf "$B"/kit/sharc-lab-studio-kit* "$B"/kit/work
fi
CC=${CC:-gcc-13} CXX=${CXX:-g++-13} cmake -S . -B "$B" -DCMAKE_BUILD_TYPE=Release -DLAB_SNDPULSAR_FORK_DIR="$LAB_SNDPULSAR_FORK_DIR" >/dev/null
cmake --build "$B" -j "${LAB_JOBS:-4}" --target lab-asm lab_module_encode integration_v10probe integration_v11probe >/dev/null
python3 -B -I integration/studio_kit/build_kit.py "$ROOT" "$B/assembler/lab-asm" "$B/module/lab_module_encode" \
  "$B/integration/integration_v10probe" "$LAB_SNDPULSAR_FORK_DIR/tools" "$B/kit" \
  ${T2B:+--t2b "$ROOT/$B/integration/integration_v11probe"} ${T3:+--t3 "$ROOT/$B/integration/integration_v11probe" "$T3"}
cmake --build "$B" -j "${LAB_JOBS:-4}" >/dev/null
(cd "$B" && ctest -R '^integration\.studio_kit\.' --output-on-failure -j "${LAB_JOBS:-4}")
K=sharc-lab-studio-kit${T2B:+-t2b}${T3:+-$T3}.tar.gz
echo "kit: $ROOT/$B/kit/$K"
sha256sum "$B/kit/$K"
