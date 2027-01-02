#!/usr/bin/env bash
# G4p acceptance (D-031, MODULE-PACKAGING.md): the G3i list + module packaging; clean Debug and Release trees, GCC 13,
# the upstream host-only loader required (LAB_SNDPULSAR_DIR, read only; no hardware, no operator step).
set -euo pipefail
export CC="${CC:-/usr/bin/gcc-13}"
export CXX="${CXX:-/usr/bin/g++-13}"
cd "$(dirname "$0")/.."
j=${LAB_JOBS:-4}
# External checkouts (never inside the repository): default <repo>/../sharc-lab-external, override with LAB_EXTERNAL.
EXT="${LAB_EXTERNAL:-$PWD/../sharc-lab-external}"
export LAB_SNDPULSAR_DIR="${LAB_SNDPULSAR_DIR:-$EXT/module/snd-pulsar}"
[[ -f $LAB_SNDPULSAR_DIR/tools/pulsar_modules.py ]] || { echo "LAB_SNDPULSAR_DIR not a snd-pulsar checkout"; exit 1; }
export LAB_SNDPULSAR_FORK_DIR="${LAB_SNDPULSAR_FORK_DIR:-$EXT/studio/fork-f13e583}"
[[ -f $LAB_SNDPULSAR_FORK_DIR/tools/pulsar_modules.py ]] || { echo "LAB_SNDPULSAR_FORK_DIR not the fork checkout (D-032)"; exit 1; }
# The earlier kit pin 739a2a6 (D-052): module *_fork_old tests and the rehearsals of the kits of rounds <= 6.
export LAB_SNDPULSAR_FORK_DIR_OLD="${LAB_SNDPULSAR_FORK_DIR_OLD:-$EXT/studio/fork-739a2a6}"
[[ -f $LAB_SNDPULSAR_FORK_DIR_OLD/tools/pulsar_modules.py ]] || { echo "LAB_SNDPULSAR_FORK_DIR_OLD not the 739a2a6 fork checkout (D-052)"; exit 1; }
# The round 11 kit pin 53ea7cdb (D-055 M2): the t3r11 rehearsals and guards.
export LAB_SNDPULSAR_FORK_DIR_R11="${LAB_SNDPULSAR_FORK_DIR_R11:-$EXT/studio/fork-53ea7cdb}"
[[ -f $LAB_SNDPULSAR_FORK_DIR_R11/tools/pulsar_modules.py ]] || { echo "LAB_SNDPULSAR_FORK_DIR_R11 not the 53ea7cdb fork checkout (D-055)"; exit 1; }
# g21k route-2 build for research.g21k.probeext.fixture (D-040; runs asm21k in a --network none container).
export LAB_G21K_BUILD="${LAB_G21K_BUILD:-$EXT/g21k/runall/build-m32}"
[[ -d $LAB_G21K_BUILD ]] || { echo "LAB_G21K_BUILD not the g21k route-2 build"; exit 1; }
[[ $j =~ ^[1-9][0-9]*$ ]] || exit 2
expected=(contract vectors decoder.valid decoder.invalid machine.product machine.alias
          machine.errors oracle.exact oracle.repeat integration.selftest integration.tsv
          integration.review integration.protocol integration.g2 integration.alias
          integration.negative contract.v2 decoder.v2.valid decoder.v2.invalid
          decoder.v2.sweep machine.v2.ssfr machine.v2.memory machine.v2.branch machine.v2.kernel
          machine.v2.atomic oracle.v2.exact oracle.v2.repeat oracle.v2.rejected integration.v2.selftest
          integration.v2.tsv integration.v2.review integration.v2.kernel integration.v2.ssfr
          integration.v2.negative integration.v2.protocol mismatch.stimulus mismatch.discriminate
          mismatch.reject integration.g21k.v1 integration.g21k.v2
          contract.v3 decoder.v3.valid decoder.v3.invalid decoder.v3.sweep
          machine.v3.float machine.v3.flags machine.v3.cond machine.v3.memory machine.v3.kernels
          machine.v3.atomic machine.v3.random oracle.v3.exact oracle.v3.repeat oracle.v3.kernels
          integration.v3.selftest integration.v3.tsv integration.v3.asm integration.v3.ops
          integration.v3.cond integration.v3.kernels integration.v3.negative integration.v3.protocol
          machine.v3.v031 contract.v4 integration.v4.selftest integration.v4.tsv integration.v4.asm
          integration.v4.ops integration.v4.jumps integration.v4.kernels integration.v4.negative
          integration.v4.protocol integration.v4.v3-ops integration.v4.v3-cond integration.v4.v3-kernels
          decoder.v4.valid decoder.v4.invalid decoder.v4.sweep decoder.v4.v3_equiv machine.v4.jump machine.v4.mf
          machine.v4.random machine.v4.program machine.v4.atomic machine.v4.v3same oracle.v4.exact oracle.v4.kernels
          oracle.v4.repeat oracle.v4.mutation
          contract.v5 integration.v5.selftest integration.v5.tsv integration.v5.asm integration.v5.ops
          integration.v5.jumps integration.v5.kernels integration.v5.negative integration.v5.protocol
          integration.v5.v4-ops integration.v5.v4-jumps integration.v5.v4-kernels integration.v5.v3-ops
          integration.v5.v3-cond integration.v5.v3-kernels
          decoder.v5.valid decoder.v5.invalid decoder.v5.sweep decoder.v5.v4_equiv machine.v5.jumppc machine.v5.overlap machine.v5.random machine.v5.program machine.v5.atomic machine.v5.v4same oracle.v5.ops oracle.v5.kernels oracle.v5.repeat oracle.v5.mutation
          contract.v6 integration.v6.selftest integration.v6.tsv integration.v6.asm integration.v6.branches
          integration.v6.ops integration.v6.kernels integration.v6.negative integration.v6.protocol
          integration.v6.v5-ops integration.v6.v5-jumps integration.v6.v5-kernels integration.v6.v5-negative
          integration.v6.v4-ops integration.v6.v4-jumps integration.v6.v4-kernels integration.v6.v3-ops
          integration.v6.v3-cond integration.v6.v3-kernels
          research.g21k.v6.kernels research.g21k.v6.corpus research.g21k.v6.reject research.g21k.v6.fields
          decoder.v6.valid decoder.v6.invalid decoder.v6.sweep decoder.v6.v5_equiv machine.v6.call machine.v6.fields machine.v6.random machine.v6.program machine.v6.atomic machine.v6.v5same oracle.v6.ops oracle.v6.kernels oracle.v6.repeat oracle.v6.mutation
          contract.v7 integration.v7.selftest integration.v7.tsv integration.v7.asm integration.v7.loops
          integration.v7.ops integration.v7.kernels integration.v7.negative integration.v7.protocol
          integration.v7.v6-ops integration.v7.v6-branches integration.v7.v6-kernels integration.v7.v6-negative
          integration.v7.v5-ops integration.v7.v5-jumps integration.v7.v5-kernels integration.v7.v5-negative
          integration.v7.v4-ops integration.v7.v4-jumps integration.v7.v4-kernels integration.v7.v3-ops
          integration.v7.v3-cond integration.v7.v3-kernels
          decoder.v7.invalid decoder.v7.sweep decoder.v7.v6_equiv decoder.v7.valid
          machine.v7.atomic machine.v7.fields machine.v7.loop machine.v7.program machine.v7.random machine.v7.v6same
          oracle.v7.kernels oracle.v7.mutation oracle.v7.ops oracle.v7.repeat
          research.g21k.v7.corpus research.g21k.v7.fields research.g21k.v7.kernels research.g21k.v7.reject
          contract.v8 integration.v8.selftest integration.v8.tsv integration.v8.asm integration.v8.ops integration.v8.kernels integration.v8.negative integration.v8.protocol integration.v8.v7-loops integration.v8.v7-ops integration.v8.v7-kernels integration.v8.v7-negative integration.v8.v6-ops integration.v8.v6-branches integration.v8.v6-kernels integration.v8.v6-negative integration.v8.v5-ops integration.v8.v5-jumps integration.v8.v5-kernels integration.v8.v5-negative integration.v8.v4-ops integration.v8.v4-jumps integration.v8.v4-kernels integration.v8.v3-ops integration.v8.v3-cond integration.v8.v3-kernels
          decoder.v8.invalid decoder.v8.sweep decoder.v8.v7_equiv decoder.v8.valid machine.v8.alu machine.v8.cop machine.v8.fields machine.v8.random machine.v8.v7same oracle.v8.kernels oracle.v8.mutation oracle.v8.ops oracle.v8.repeat research.g21k.v8.corpus research.g21k.v8.fields research.g21k.v8.kernels research.g21k.v8.reject
          integration.asm.roundtrip assembler.unit assembler.roundtrip assembler.corpus assembler.reject assembler.kernels
          integration.a8.threeway oracle.a8.rows oracle.a8.second oracle.a8.mutation
          contract.v9 decoder.v9.invalid decoder.v9.sweep decoder.v9.v8_equiv decoder.v9.valid integration.v9.asm integration.v9.kernels integration.v9.ops machine.v9.dag machine.v9.fields machine.v9.random machine.v9.seq machine.v9.v8same oracle.v9.kernels oracle.v9.mutation oracle.v9.ops oracle.v9.repeat oracle.v9.second research.g21k.v9.corpus research.g21k.v9.fields research.g21k.v9.kernels research.g21k.v9.reject
          llvm_sharc.v9.golden llvm_sharc.v9.emulator
          contract.v10 decoder.v10.invalid decoder.v10.sweep decoder.v10.v9_equiv decoder.v10.valid integration.v10.asm integration.v10.kernels integration.v10.ops machine.v10.cop machine.v10.fields machine.v10.random machine.v10.shift machine.v10.v9same oracle.v10.kernels oracle.v10.mutation oracle.v10.ops oracle.v10.repeat oracle.v10.second research.g21k.v10.corpus research.g21k.v10.fields research.g21k.v10.kernels research.g21k.v10.reject
          integration.a8v9.threeway oracle.a8v9.rows oracle.a8v9.repeat oracle.a8v9.second oracle.a8v9.mutation
          llvm_sharc.v10.asm.xorshift llvm_sharc.v10.asm.bitcrush llvm_sharc.v10.asm.field12 llvm_sharc.v10.asm.flagrot llvm_sharc.v10.golden llvm_sharc.v10.emulator
          integration.a8v10.threeway oracle.a8v10.rows oracle.a8v10.repeat oracle.a8v10.second oracle.a8v10.mutation
          assembler.obj.forms assembler.obj.reject assembler.obj.property
          llvm_sharc.module.emulator
          research.g21k.reloc.fixture research.g21k.reloc.consistency research.g21k.reloc.findings research.g21k.reloc.reader
          research.g21k.kmod.fixture research.g21k.kmod.consistency research.g21k.kmod.findings
          module.kmod.build module.kmod.reader module.kmod.inspector module.kmod.reimpl module.kmod.negative module.kmod.cycles module.kmod.link module.kmod.upstream
          module.loader.upstream module.noop.upstream
          integration.g4.reloc.synthetic integration.g4.reloc.kmod integration.g4.exec integration.g4.exec.negative
          module.loader.upstream_fork module.noop.upstream_fork module.loader.rack_fork module.noop.rack_fork
          module.kmod.upstream_fork module.kmod.link_fork module.kmod.rack_fork
          integration.studio_kit.rehearsal integration.studio_kit.rehearsal.corrupt integration.studio_kit.rehearsal.nomove
          contract.v11 decoder.v11.valid decoder.v11.invalid decoder.v11.sweep decoder.v11.v10_equiv
          machine.v11.rnd32 machine.v11.mode1 machine.v11.v10same machine.v11.random
          machine.v11.v10vec.shift machine.v11.v10vec.cop machine.v11.v10vec.fields machine.v11.v10vec.random
          oracle.v11.ops oracle.v11.repeat oracle.v11.second oracle.v11.mutation
          oracle.a8v11.rows oracle.a8v11.studio oracle.a8v11.repeat oracle.a8v11.second oracle.a8v11.mutation
          assembler.v11.encode assembler.v11.text assembler.v11.fixtures assembler.v11.obj assembler.v11.decode
          research.g21k.v11.fixture research.g21k.v11.consistency research.g21k.v11.fields research.g21k.v11.findings
          integration.v11.ops integration.v11.asm integration.a8v11.threeway
          integration.studio.t2.rnd32 integration.studio.t2.replay_v11 integration.studio.t2.oracle_blind
          module.kmod.mode1_decode module.kmod.mode1_exec module.kmod.mode1_link3 module.kmod.mode1_link3_fork
          integration.studio_kit.t2b.rehearsal integration.studio_kit.t2b.rehearsal.wrongmode
          integration.studio.t2b.mode1 integration.studio.t2b.rnd32 integration.studio.t2b.replay_v11
          integration.studio_kit.t3.rehearsal integration.studio.t3.model integration.studio_kit.t3r2.rehearsal
          integration.studio.t3r2.model
          contract.v12 machine.v12.brute machine.v12.lifted machine.v12.unknown machine.v12.v10vec.cop machine.v12.v10vec.fields machine.v12.v10vec.random machine.v12.v10vec.shift machine.v12.v11same machine.v12.v11vec.mode1 machine.v12.v11vec.random machine.v12.v11vec.rnd32 machine.v12.v11vec.v10same oracle.v12.coverage oracle.v12.exact oracle.v12.repeat oracle.v12.studio oracle.v12.v11
          integration.v12.ops integration.studio.t3.replay_v12 integration.studio.t2.replay_v12
          integration.corpus.tools
          assembler.probeext.decode assembler.probeext.encode assembler.probeext.fixture assembler.probeext.normal assembler.probeext.obj assembler.probeext.reject assembler.probeext.text
          research.g21k.probeext.consistency research.g21k.probeext.fields research.g21k.probeext.findings research.g21k.probeext.fixture research.g21k.probeext.probes
          module.cycles.probeext.dot module.cycles.probeext.forms module.cycles.probeext.modify module.cycles.probeext.mutation module.cycles.probeext.reject
          integration.probeext.asm integration.studio_kit.t3r3.rehearsal
          integration.studio.t3r3.flags integration.studio.t3r3.model
          integration.studio_kit.t3r4.rehearsal integration.studio_kit.t3r5.rehearsal integration.studio_kit.t3r6.rehearsal integration.studio_kit.t3r6.guards integration.studio_kit.t3r7.rehearsal integration.studio_kit.t3r7.rehearsal.negative integration.studio_kit.t3r7.guards integration.studio_kit.t3r8.rehearsal integration.studio_kit.t3r8.rehearsal.negative integration.studio_kit.t3r8.rehearsal.leak integration.studio_kit.t3r8.rehearsal.reorder integration.studio_kit.t3r8.rehearsal.sigint integration.studio_kit.t3r8.guards integration.studio_kit.t3r9.rehearsal integration.studio_kit.t3r9.rehearsal.negative integration.studio_kit.t3r9.rehearsal.tear integration.studio_kit.t3r9.rehearsal.drop integration.studio_kit.t3r9.rehearsal.coalesce integration.studio_kit.t3r9.rehearsal.sigint integration.studio_kit.t3r9.guards integration.studio_kit.t3r10.rehearsal integration.studio_kit.t3r10.rehearsal.negative integration.studio_kit.t3r10.rehearsal.sigint integration.studio_kit.t3r10.rehearsal.premise_abort integration.studio_kit.t3r10.guards integration.studio_kit.t3r11.rehearsal integration.studio_kit.t3r11.rehearsal.negative integration.studio_kit.t3r11.rehearsal.lost_clear integration.studio_kit.t3r11.rehearsal.bset_extra integration.studio_kit.t3r11.rehearsal.nopoke integration.studio_kit.t3r11.rehearsal.stuck integration.studio_kit.t3r11.rehearsal.sigint integration.studio_kit.t3r11.guards module.syncslots.driver739 module.kmod.mode1_decode.driver739 module.loader.upstream_fork_old module.noop.upstream_fork_old module.loader.rack_fork_old module.noop.rack_fork_old module.kmod.upstream_fork_old module.kmod.link_fork_old module.kmod.rack_fork_old module.kmod.mode1_link3_fork_old module.syncslots.fork_old integration.studio.t3r5run.facts contract.v15 contract.v16 assembler.v17.cli assembler.v17.normal assembler.v17.refuse assembler.v17.roundtrip assembler.v17.words contract.v17 oracle.v17.exact oracle.v17.repeat oracle.v17.coverage oracle.v17.diff oracle.v17.words integration.v17.ops decoder.v17.fixtures decoder.v17.type14_reloc decoder.v17.invalid decoder.v17.manual decoder.v17.sweep decoder.v17.v16_equiv decoder.v17.valid machine.v17.mode1 machine.v17.refuse machine.v17.settle machine.v17.switch0 machine.v17.switched machine.v17.v16_equiv research.g21k.v17mode1.compare research.g21k.v17mode1.fields research.g21k.v17mode1.probes integration.v16.ops integration.studio.t3r3.flags_v16 integration.studio.t3r4run.flags_v16 integration.studio.t3r5run.flags_v16 integration.studio.t3r6run.flags_v16 integration.studio.t3r6run.facts integration.studio.t3r7run.facts integration.studio.t3r7run.facts_run2 integration.studio.t3r7run.xdsp_facts oracle.v16.exact oracle.v16.repeat oracle.v16.coverage oracle.v16.diff oracle.v16.words machine.v16.ssfr machine.v16.sz machine.v16.refine machine.v16.switched research.g21k.v16sz.probes research.g21k.v16sz.fields research.g21k.v16sz.compare decoder.v16.valid decoder.v16.invalid decoder.v16.sweep decoder.v16.v13_equiv assembler.v16.words assembler.v16.refuse assembler.v16.roundtrip assembler.v16.decode assembler.v16.cli assembler.v16.normal module.syncslots.capacity module.writer.spill module.writer.spill.negative module.writer.local module.writer.local.negative module.loader.local_exec module.syncslots.bus module.syncslots.fork_bus module.writer.mode1 module.writer.mode1.negative module.loader.mode1_exec module.writer.async module.writer.async.negative module.loader.async_exec module.loader.async_value_fork module.loader.async_value_fork_old module.loader.async_wire_fork module.loader.async_wire_fork_old module.writer.tables.build module.writer.tables.negative module.loader.tables_fork module.loader.tables_fork_old module.loader.tables_exec module.loader.tables_exec_fork module.writer.outpairs module.writer.outpairs.negative module.loader.outpairs_graph module.loader.outpairs_graph_old graph.overhead.table graph.overhead.sum graph.fusion.sketch module.syncslots.full module.syncslots.local module.syncslots.shared module.syncslots.dsp5 module.syncslots.cli module.syncslots.fork scripts.install_deps_debian13.dryrun machine.v15.h1 machine.v15.extend oracle.v15.exact oracle.v15.repeat oracle.v15.coverage oracle.v15.diff integration.v15.ops integration.studio.t3r3.flags_v15 integration.studio.t3r4run.flags_v15 integration.studio.t3r5run.flags_v15 llvm_sharc.v11.golden llvm_sharc.v12.golden llvm_sharc.v13.asm.shift16 llvm_sharc.v13.module.asm.shift16 llvm_sharc.v13.asm.arp8 llvm_sharc.v13.module.asm.arp8 llvm_sharc.v13.asm.chord4 llvm_sharc.v13.module.asm.chord4 llvm_sharc.v13.asm.stress13 llvm_sharc.v13.module.asm.stress13 llvm_sharc.v13.nospill llvm_sharc.v13.cycles llvm_sharc.v13.golden llvm_sharc.v14.asm.bitgate llvm_sharc.v14.asm.trigmask llvm_sharc.v14.asm.bitrev llvm_sharc.v14.asm.clkdiv2n llvm_sharc.v14.asm.step_seq llvm_sharc.v14.cycles llvm_sharc.v14.golden llvm_sharc.v14.negative llvm_sharc.v14.emulator llvm_sharc.v14.module llvm_sharc.v15.asm.modesel llvm_sharc.v15.asm.drumsw llvm_sharc.v15.asm.chordtab llvm_sharc.v15.asm.median5 llvm_sharc.v15.asm.wavelut llvm_sharc.v15.cycles llvm_sharc.v15.golden llvm_sharc.v15.negative llvm_sharc.v15.emulator llvm_sharc.v15.module llvm_sharc.v16.golden llvm_sharc.v16.negative llvm_sharc.v16.emulator llvm_sharc.v16.module llvm_sharc.v16.cycles llvm_sharc.v17.golden llvm_sharc.v17.negative llvm_sharc.v17.emulator llvm_sharc.v17.module llvm_sharc.v18.golden llvm_sharc.v18.negative llvm_sharc.v18.emulator llvm_sharc.v18.module llvm_sharc.v18.cycles llvm_sharc.v16.asm.gain_f32 llvm_sharc.v16.asm.biquad llvm_sharc.v16.asm.clip_knee llvm_sharc.v16.asm.shaper2 llvm_sharc.v16.asm.decay_nest llvm_sharc.v16.asm.fir8 llvm_sharc.v16.asm.stress13 llvm_sharc.v16.asm.modesel llvm_sharc.v16.asm.drumsw llvm_sharc.v16.asm.q31_pan  llvm_sharc.v13.squeeze llvm_sharc.v13.emulator llvm_sharc.v13.module llvm_sharc.v13.random.21065 llvm_sharc.v13.random.21066 llvm_sharc.v13.random.21067 llvm_sharc.v13.random.21068 llvm_sharc.v12.mul llvm_sharc.v12.emulator llvm_sharc.v12.asm.chooser llvm_sharc.v12.asm.step_seq llvm_sharc.v12.asm.mul_const llvm_sharc.module.asm.chooser llvm_sharc.module.asm.step_seq llvm_sharc.module.asm.mul_const llvm_sharc.golden.version_neutral llvm_sharc.golden.version_neutral.negative llvm_sharc.golden.version_neutral.cxx llvm_sharc.v11.bias llvm_sharc.v11.emulator llvm_sharc.v11.asm.gate_hyst llvm_sharc.v11.asm.gate_hyst_f llvm_sharc.v11.asm.gate_edge llvm_sharc.v11.asm.clock_div integration.studio.t3r4.flags_v13 integration.studio.t3r4.condl_v13 integration.studio.t3r4run.flags_v13 integration.studio.t3r4run.condl_v13 contract.v14 integration.v14.ops integration.studio.t3r3.flags_v14 integration.studio.t3r4.flags_v14 integration.studio.t3r4run.flags_v14 integration.studio.t3r4run.condl_v14 machine.v14.flags machine.v14.refine oracle.v14.exact oracle.v14.repeat oracle.v14.coverage oracle.v14.diff contract.v13 integration.v13.ops integration.v13.asm integration.studio.t3r3.flags_v13
          decoder.v13.valid decoder.v13.invalid decoder.v13.sweep decoder.v13.v11_equiv decoder.v13.fixtures
          assembler.v13.encode assembler.v13.text assembler.v13.fixture assembler.v13.corpus assembler.v13.cli
          machine.v13.flags machine.v13.forms machine.v13.until machine.v13.brute machine.v13.v12same
          oracle.v13.exact oracle.v13.second oracle.v13.repeat oracle.v13.coverage oracle.v13.equivalence oracle.v13.studio)
for f in experimental/llvm-sharc/expected/module/*.s; do expected+=("llvm_sharc.module.asm.$(basename "$f" .s)"); done
# Debug and Release run concurrently in their own trees (LAB_JOBS split between them); LAB_G4P_SERIAL=1 runs them one
# after the other with the full LAB_JOBS each. Each configuration's output goes to its own log, printed in order.
run_cfg() {
  local cfg=$1 cj=$2 dir listed out t
  dir=build-g4p-${cfg,,}
  
  rm -rf "$dir"
  cmake -S . -B "$dir" -DCMAKE_BUILD_TYPE=$cfg >/dev/null
  grep -q 'CMAKE_CXX_COMPILER:FILEPATH=.*g++-1[3-9]' "$dir/CMakeCache.txt" || { echo "not GCC 13+"; exit 1; }
  cmake --build "$dir" --parallel "$cj" >/dev/null
  listed=$(ctest --test-dir "$dir" -N)
  for t in "${expected[@]}"; do
    grep -qE "Test +#[0-9]+: $t\$" <<<"$listed" || { echo "MISSING ctest $t in $cfg"; exit 1; }
  done
  echo "== $cfg ($dir): $(grep -c 'Test *#' <<<"$listed") tests listed"
  out=$(ctest --test-dir "$dir" --output-on-failure --parallel "$cj") || { echo "$out"; exit 1; }
  echo "$out" | tail -12
  for t in module.kmod.upstream module.loader.upstream module.noop.upstream module.loader.upstream_fork \
           module.noop.upstream_fork module.loader.rack_fork module.noop.rack_fork module.kmod.upstream_fork \
           module.kmod.link_fork module.kmod.rack_fork integration.studio_kit.rehearsal \
           integration.studio_kit.rehearsal.corrupt integration.studio_kit.rehearsal.nomove module.kmod.mode1_exec \
           module.kmod.mode1_link3 module.kmod.mode1_link3_fork integration.studio_kit.t2b.rehearsal \
           integration.studio_kit.t2b.rehearsal.wrongmode integration.studio_kit.t3.rehearsal \
           integration.studio_kit.t3r2.rehearsal; do
    if echo "$out" | grep -qE "[0-9]+ - $t \(Skipped\)"; then echo "SKIPPED required test $t in $cfg"; exit 1; fi
  done
}
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
if [[ ${LAB_G4P_SERIAL:-0} == 1 ]]; then
  for cfg in Debug Release; do run_cfg "$cfg" "$j" || exit 1; done
else
  half=$(( j > 1 ? j / 2 : 1 ))
  for cfg in Debug Release; do ( (run_cfg "$cfg" "$half") > "$logs/$cfg.log" 2>&1; echo $? > "$logs/$cfg.rc" ) & done
  wait
  rc=0
  for cfg in Debug Release; do cat "$logs/$cfg.log"; [[ $(cat "$logs/$cfg.rc" 2>/dev/null) == 0 ]] || rc=1; done
  [[ $rc == 0 ]] || exit 1
fi
