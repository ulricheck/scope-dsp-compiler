# SHARC Lab module lane (G4 offline preparation, D-017). Owned by lab/module.
# Offline only: no device, PCI, /dev, daemon or network access in any test.
set(LAB_MODULE_WARNINGS -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror)

add_library(lab_module_encoder STATIC src/encoder.cpp)
target_include_directories(lab_module_encoder PUBLIC include)
target_link_libraries(lab_module_encoder PUBLIC lab_contract)
target_compile_options(lab_module_encoder PRIVATE ${LAB_MODULE_WARNINGS})

add_executable(lab_module_encode src/encode_cli.cpp)
target_link_libraries(lab_module_encode PRIVATE lab_module_encoder)
target_compile_options(lab_module_encode PRIVATE ${LAB_MODULE_WARNINGS})

set(_mod_py ${Python3_EXECUTABLE} -I)
set(_mod_dir ${CMAKE_CURRENT_SOURCE_DIR})
set(_mod_out ${CMAKE_CURRENT_BINARY_DIR})

# ---- encoder ---------------------------------------------------------------
add_executable(module_encoder_test tests/encoder_test.cpp)
target_compile_options(module_encoder_test PRIVATE ${LAB_MODULE_WARNINGS})
target_link_libraries(module_encoder_test PRIVATE lab_module_encoder)
add_test(NAME module.encoder.external
         COMMAND module_encoder_test external ${PROJECT_SOURCE_DIR}/integration/kernels/gain.tsv
                 ${PROJECT_SOURCE_DIR}/integration/review_cases.tsv)
add_test(NAME module.encoder.golden COMMAND module_encoder_test golden)
add_test(NAME module.encoder.negative COMMAND module_encoder_test negative)
if(TARGET lab_decoder)
  target_link_libraries(module_encoder_test PRIVATE lab_decoder)
  target_compile_definitions(module_encoder_test PRIVATE LAB_MODULE_HAVE_DECODER=1)
  add_test(NAME module.encoder.roundtrip COMMAND module_encoder_test roundtrip)
  set_tests_properties(module.encoder.roundtrip PROPERTIES TIMEOUT 300)
endif()
add_test(NAME module.encoder.cli
         COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py cli
                 --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_cli)
add_test(NAME module.encoder.g21k
         COMMAND ${_mod_py} ${_mod_dir}/tests/check_g21k.py
                 --encode $<TARGET_FILE:lab_module_encode> --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_g21k)
set_tests_properties(module.encoder.g21k PROPERTIES SKIP_RETURN_CODE 77)

# ---- writer / reader / cycles / loader (Python, stdlib only) ---------------
set(LAB_SNDPULSAR_DIR "$ENV{LAB_SNDPULSAR_DIR}" CACHE PATH
    "Optional read-only snd-pulsar checkout pinned at ff06f21 (outside all checkouts) for module.loader.upstream")
set(LAB_SNDPULSAR_FORK_DIR "$ENV{LAB_SNDPULSAR_FORK_DIR}" CACHE PATH
    "Optional read-only checkout of the owner's snd-pulsar fork, integration f13e583 (module pin from round 7), for *_fork")
set(LAB_SNDPULSAR_FORK_DIR_OLD "$ENV{LAB_SNDPULSAR_FORK_DIR_OLD}" CACHE PATH
    "Optional read-only checkout of the fork at 739a2a6 (loader files = 6a1f116, D-032), for *_fork_old")
foreach(_c IN ITEMS writer.build writer.deterministic writer.inspector writer.reader writer.negative
                    writer.no_scrambled cycles.model cycles.clock cycles.reject
                    loader.reimpl loader.reimpl_negative
                    noop.build noop.nop_literal noop.inspector noop.reader noop.cycles noop.reimpl)
  add_test(NAME module.${_c}
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py ${_c}
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_${_c}
                   --root ${PROJECT_SOURCE_DIR})
endforeach()
set_tests_properties(module.noop.nop_literal PROPERTIES SKIP_RETURN_CODE 77)
foreach(_c IN ITEMS loader.upstream encoder.sharc_dis noop.upstream)
  add_test(NAME module.${_c}
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py ${_c}
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_${_c}
                   --root ${PROJECT_SOURCE_DIR} --sndpulsar "${LAB_SNDPULSAR_DIR}" --pin ff06f21)
  set_tests_properties(module.${_c} PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
endforeach()
# The same against the fork, plus the studio path Rack(board=PULSAR2) on DSP 3 (*.rack_fork): *_fork at the
# pin f13e583 (LAB_SNDPULSAR_FORK_DIR), *_fork_old at 6a1f116 = the 739a2a6 loader files (LAB_SNDPULSAR_FORK_DIR_OLD).
foreach(_c IN ITEMS loader.upstream noop.upstream loader.rack noop.rack)
  foreach(_v IN ITEMS fork fork_old)
    if(_v STREQUAL "fork")
      set(_fdir "${LAB_SNDPULSAR_FORK_DIR}")
      set(_fpin f13e583)
    else()
      set(_fdir "${LAB_SNDPULSAR_FORK_DIR_OLD}")
      set(_fpin 6a1f116)
    endif()
    add_test(NAME module.${_c}_${_v}
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py ${_c}
                     --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_${_c}_${_v}
                     --root ${PROJECT_SOURCE_DIR} --sndpulsar "${_fdir}" --pin ${_fpin})
    set_tests_properties(module.${_c}_${_v} PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
  endforeach()
endforeach()

# Executes relocated kernel words in the lab machine (contract v0.2 emulator).
if(TARGET lab_machine AND TARGET lab_decoder)
  add_executable(module_kernel_exec tests/kernel_exec.cpp)
  target_compile_options(module_kernel_exec PRIVATE ${LAB_MODULE_WARNINGS})
  target_link_libraries(module_kernel_exec PRIVATE lab_machine lab_decoder)
  add_test(NAME module.loader.exec
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py loader.exec
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_loader.exec
                   --root ${PROJECT_SOURCE_DIR} --exec $<TARGET_FILE:module_kernel_exec>)
  add_test(NAME module.noop.exec
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py noop.exec
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_noop.exec
                   --root ${PROJECT_SOURCE_DIR} --exec $<TARGET_FILE:module_kernel_exec>)
  add_test(NAME module.cycles.machine_steps
           COMMAND module_kernel_exec steps ${PROJECT_SOURCE_DIR}/integration/kernels/gain.tsv)
endif()

# ---- G4 kernel modules (MODULE-PACKAGING.md s.4; kernel list kernels/modules.tsv) --------
# Sources are assembled by the assembler lane's lab-asm --format obj (lab.obj.v1).
if(TARGET lab-asm)
  foreach(_c IN ITEMS build reader inspector reimpl negative cycles link upstream)
    add_test(NAME module.kmod.${_c}
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.${_c} --sndpulsar "${LAB_SNDPULSAR_DIR}"
                     --pin ff06f21)
    set_tests_properties(module.kmod.${_c} PROPERTIES TIMEOUT 600)
  endforeach()
  set_tests_properties(module.kmod.upstream PROPERTIES SKIP_RETURN_CODE 77)
  # D-050: the .abi `spill <addr> <N>` line (experimental/llvm-sharc/IR-SUBSET-V13.md s.2/s.4) on the V13 kernels
  add_test(NAME module.writer.spill
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_spill.py spill --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.spill)
  add_test(NAME module.writer.spill.negative
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_spill.py negative --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.spill.negative)
  set_tests_properties(module.writer.spill module.writer.spill.negative PROPERTIES TIMEOUT 300)
  # IR-SUBSET-V15 s.3 local arrays: the .abi `local` line and the local area (median5, wavelut); exec runs
  # the linked images at two placements on lab::v16 (module_kernel_exec_v16)
  add_test(NAME module.writer.local
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_local.py build --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.local)
  add_test(NAME module.writer.local.negative
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_local.py negative --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.local.negative)
  set_tests_properties(module.writer.local module.writer.local.negative PROPERTIES TIMEOUT 300)
  if(TARGET lab_machine AND TARGET lab_decoder)
    add_executable(module_kernel_exec_v16 tests/kernel_exec_v16.cpp)
    target_compile_options(module_kernel_exec_v16 PRIVATE ${LAB_MODULE_WARNINGS})
    target_link_libraries(module_kernel_exec_v16 PRIVATE lab_machine lab_decoder)
    add_test(NAME module.loader.local_exec
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_local.py exec --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_loader.local_exec
                     --exec $<TARGET_FILE:module_kernel_exec_v16> --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
    set_tests_properties(module.loader.local_exec PROPERTIES TIMEOUT 600)
  endif()
  # async_in pads, phase 1 (module/ASYNC-PADS.md s.6): kernels/kmod/kasync; the fork cases compare the host
  # value cells and the async wires with the pin's own set_in_pad / Rack.connect (f13e583 and 6a1f116)
  add_test(NAME module.writer.async
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_async.py build --asm $<TARGET_FILE:lab-asm>
                   --work ${_mod_out}/t_writer.async)
  add_test(NAME module.writer.async.negative
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_async.py negative --asm $<TARGET_FILE:lab-asm>
                   --work ${_mod_out}/t_writer.async.negative)
  set_tests_properties(module.writer.async module.writer.async.negative PROPERTIES TIMEOUT 300)
  foreach(_c IN ITEMS value wire)
    add_test(NAME module.loader.async_${_c}_fork
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_async.py fork_${_c} --asm $<TARGET_FILE:lab-asm>
                     --work ${_mod_out}/t_loader.async_${_c}_fork --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
    add_test(NAME module.loader.async_${_c}_fork_old
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_async.py fork_${_c} --asm $<TARGET_FILE:lab-asm>
                     --work ${_mod_out}/t_loader.async_${_c}_fork_old --sndpulsar "${LAB_SNDPULSAR_FORK_DIR_OLD}"
                     --pin 6a1f116)
    set_tests_properties(module.loader.async_${_c}_fork module.loader.async_${_c}_fork_old
                         PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
  endforeach()
  if(TARGET lab_machine AND TARGET lab_decoder)
    add_test(NAME module.loader.async_exec
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_async.py exec --asm $<TARGET_FILE:lab-asm>
                     --work ${_mod_out}/t_loader.async_exec --exec $<TARGET_FILE:module_kernel_exec_v16>)
    set_tests_properties(module.loader.async_exec PROPERTIES TIMEOUT 300)
  endif()
  # IR-SUBSET-V16 (contract v0.17, per-module RND32): the .abi `mode1save` line and the MODE1 save word on the
  # 10 golden kernels; exec runs them at two placements on lab::v17 against their absolute text
  add_test(NAME module.writer.mode1
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_mode1.py build --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.mode1)
  add_test(NAME module.writer.mode1.negative
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_mode1.py negative --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.mode1.negative)
  set_tests_properties(module.writer.mode1 module.writer.mode1.negative PROPERTIES TIMEOUT 300)
  if(TARGET lab_machine AND TARGET lab_decoder)
    add_executable(module_kernel_exec_v17 tests/kernel_exec_v17.cpp)
    target_compile_options(module_kernel_exec_v17 PRIVATE ${LAB_MODULE_WARNINGS})
    target_link_libraries(module_kernel_exec_v17 PRIVATE lab_machine lab_decoder)
    add_test(NAME module.loader.mode1_exec
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_mode1.py exec --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_loader.mode1_exec
                     --exec $<TARGET_FILE:module_kernel_exec_v17>)
    set_tests_properties(module.loader.mode1_exec PROPERTIES TIMEOUT 600)
  endif()
  # Host-writable param_array tables (module/TABLES.md, WRITER.md s.8.4): one C_EXT seg_mod symbol
  # <instance>.<slot> per param_array, written with ModuleSetValue; the IR-SUBSET-V18 table kernels
  add_executable(module_table_host tests/table_host.cpp)
  target_include_directories(module_table_host PRIVATE ${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/kernels
                             ${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/tables)
  target_compile_options(module_table_host PRIVATE ${LAB_MODULE_WARNINGS} -ffp-contract=off -fno-fast-math)
  target_compile_features(module_table_host PRIVATE cxx_std_20)
  foreach(_c IN ITEMS build negative)
    add_test(NAME module.writer.tables.${_c}
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_tables.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_writer.tables.${_c})
    set_tests_properties(module.writer.tables.${_c} PROPERTIES TIMEOUT 300)
  endforeach()
  add_test(NAME module.loader.tables_fork
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_tables.py fork --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_loader.tables_fork
                   --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
  add_test(NAME module.loader.tables_fork_old
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_tables.py fork --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_loader.tables_fork_old
                   --sndpulsar "${LAB_SNDPULSAR_FORK_DIR_OLD}" --pin 6a1f116)
  set_tests_properties(module.loader.tables_fork module.loader.tables_fork_old PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
  if(TARGET module_kernel_exec_v17)
    add_test(NAME module.loader.tables_exec
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_tables.py exec --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_loader.tables_exec
                     --exec $<TARGET_FILE:module_kernel_exec_v17> --host $<TARGET_FILE:module_table_host>)
    add_test(NAME module.loader.tables_exec_fork
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_tables.py exec --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_loader.tables_exec_fork
                     --exec $<TARGET_FILE:module_kernel_exec_v17> --host $<TARGET_FILE:module_table_host>
                     --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583 --vectors 8 --fork)
    set_tests_properties(module.loader.tables_exec module.loader.tables_exec_fork PROPERTIES
                         SKIP_RETURN_CODE 77 TIMEOUT 600)
  endif()
  # Sync output pairs (module/OUTPUT-PAIRS.md, WRITER.md s.8.5): --output-pairs gives each of 2+ outputs a
  # 2-word pair; graph: reader before/after a 2- and 3-output writer on one DSP, built with the pin's Rack
  add_test(NAME module.writer.outpairs
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_outpairs.py build --asm $<TARGET_FILE:lab-asm>
                   --work ${_mod_out}/t_writer.outpairs)
  add_test(NAME module.writer.outpairs.negative
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_outpairs.py negative --asm $<TARGET_FILE:lab-asm>
                   --work ${_mod_out}/t_writer.outpairs.negative)
  set_tests_properties(module.writer.outpairs module.writer.outpairs.negative PROPERTIES TIMEOUT 300)
  if(TARGET module_kernel_exec_v17)
    add_test(NAME module.loader.outpairs_graph
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_outpairs.py graph --asm $<TARGET_FILE:lab-asm>
                     --work ${_mod_out}/t_loader.outpairs_graph --exec $<TARGET_FILE:module_kernel_exec_v17>
                     --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
    add_test(NAME module.loader.outpairs_graph_old
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_outpairs.py graph --asm $<TARGET_FILE:lab-asm>
                     --work ${_mod_out}/t_loader.outpairs_graph_old --exec $<TARGET_FILE:module_kernel_exec_v17>
                     --sndpulsar "${LAB_SNDPULSAR_FORK_DIR_OLD}" --pin 6a1f116)
    set_tests_properties(module.loader.outpairs_graph module.loader.outpairs_graph_old PROPERTIES
                         SKIP_RETURN_CODE 77 TIMEOUT 900)
  endif()
  # Flow cycle model on the probe-only forms P1-P5 (D-040, include/lab/PROBE-EXT.md), via lab-asm --probe-ext
  foreach(_c IN ITEMS modify forms dot reject mutation)
    add_test(NAME module.cycles.probeext.${_c}
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_probeext_cycles.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --work ${_mod_out}/t_cycles.probeext.${_c})
    set_tests_properties(module.cycles.probeext.${_c} PROPERTIES TIMEOUT 300)
  endforeach()
  foreach(_c IN ITEMS upstream link rack)
    add_test(NAME module.kmod.${_c}_fork
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.${_c}_fork
                     --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583 --require-upstream)
    add_test(NAME module.kmod.${_c}_fork_old
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.${_c}_fork_old
                     --sndpulsar "${LAB_SNDPULSAR_FORK_DIR_OLD}" --pin 6a1f116 --require-upstream)
    set_tests_properties(module.kmod.${_c}_fork module.kmod.${_c}_fork_old PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 600)
  endforeach()
endif()

# ---- T2b MODE1 read-back module labmode1 (D-033, DOMAIN_V11 s.6 HV-mode1bits) on contract v0.11 ----------
# decode: lab::v11::decode of the linked words (runs now). exec: lab::v11::run, only once the machine lane's
# v0.11 (machine/execute_v11.cpp) is in the tree; until then module_kernel_exec_v11 run exits 77 (skip) and
# the run code is compiled (not linked) by module_kernel_exec_v11_run_obj so it stays warning-clean.
if(TARGET lab-asm AND TARGET lab_decoder)
  add_executable(module_kernel_exec_v11 tests/kernel_exec_v11.cpp)
  target_compile_options(module_kernel_exec_v11 PRIVATE ${LAB_MODULE_WARNINGS})
  target_link_libraries(module_kernel_exec_v11 PRIVATE lab_decoder)
  if(TARGET lab_machine AND EXISTS "${PROJECT_SOURCE_DIR}/machine/execute_v11.cpp")
    target_link_libraries(module_kernel_exec_v11 PRIVATE lab_machine)
    target_compile_definitions(module_kernel_exec_v11 PRIVATE LAB_MODULE_HAVE_V11_MACHINE=1)
  else()
    add_library(module_kernel_exec_v11_run_obj OBJECT tests/kernel_exec_v11.cpp)
    target_link_libraries(module_kernel_exec_v11_run_obj PRIVATE lab_contract)
    target_compile_options(module_kernel_exec_v11_run_obj PRIVATE ${LAB_MODULE_WARNINGS})
    target_compile_definitions(module_kernel_exec_v11_run_obj PRIVATE LAB_MODULE_HAVE_V11_MACHINE=1)
  endif()
  foreach(_c IN ITEMS decode exec)
    add_test(NAME module.kmod.mode1_${_c}
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py mode1_${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.mode1_${_c}
                     --exec $<TARGET_FILE:module_kernel_exec_v11>)
    set_tests_properties(module.kmod.mode1_${_c} PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
  endforeach()
  # the T2b kit's link (sync slot 0xC0E4 on DSP 3) under the 739a2a6 sync-block model (SYNC-SLOTS.md)
  add_test(NAME module.kmod.mode1_decode.driver739
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py mode1_decode --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.mode1_decode.driver739
                   --exec $<TARGET_FILE:module_kernel_exec_v11> --driver 739a2a6)
  set_tests_properties(module.kmod.mode1_decode.driver739 PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
  # labmode1 on DSP 3 with --loader both, against each pin (skip 77 without that checkout)
  add_test(NAME module.kmod.mode1_link3
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py mode1_link3 --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.mode1_link3
                   --sndpulsar "${LAB_SNDPULSAR_DIR}" --pin ff06f21)
  add_test(NAME module.kmod.mode1_link3_fork
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py mode1_link3 --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.mode1_link3_fork
                   --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
  add_test(NAME module.kmod.mode1_link3_fork_old
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py mode1_link3 --asm $<TARGET_FILE:lab-asm>
                   --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.mode1_link3_fork_old
                   --sndpulsar "${LAB_SNDPULSAR_FORK_DIR_OLD}" --pin 6a1f116)
  set_tests_properties(module.kmod.mode1_link3 module.kmod.mode1_link3_fork module.kmod.mode1_link3_fork_old
                       PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
endif()

# ---- cross-DSP sync-output slots (SYNC-SLOTS.md, D-048): synthetic modules with N sync outputs -------------
# Default model f13e583 (28 / 156 slots); driver739 = every case under the 739a2a6 model (12 / 236).
foreach(_c IN ITEMS capacity full local shared dsp5 cli driver739 bus)
  add_test(NAME module.syncslots.${_c}
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_sync_slots.py ${_c} --work ${_mod_out}/t_syncslots.${_c})
endforeach()
add_test(NAME module.syncslots.fork
         COMMAND ${_mod_py} ${_mod_dir}/tests/test_sync_slots.py fork --work ${_mod_out}/t_syncslots.fork
                 --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
add_test(NAME module.syncslots.fork_old
         COMMAND ${_mod_py} ${_mod_dir}/tests/test_sync_slots.py fork --work ${_mod_out}/t_syncslots.fork_old
                 --sndpulsar "${LAB_SNDPULSAR_FORK_DIR_OLD}" --pin 6a1f116)
# the daemon's own bus check (f13e583 pulsard.py, read and run by upstream_harness.py bus) against the model
add_test(NAME module.syncslots.fork_bus
         COMMAND ${_mod_py} ${_mod_dir}/tests/test_sync_slots.py fork_bus --work ${_mod_out}/t_syncslots.fork_bus
                 --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin f13e583)
set_tests_properties(module.syncslots.fork module.syncslots.fork_old module.syncslots.fork_bus
                     PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
