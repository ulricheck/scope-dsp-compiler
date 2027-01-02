# G2 integration. Guarded: targets are only added once every lane has landed.
set(_lab_g2_missing "")
foreach(_t IN ITEMS lab_decoder lab_machine)
  if(NOT TARGET ${_t})
    list(APPEND _lab_g2_missing ${_t})
  endif()
endforeach()
foreach(_f IN ITEMS decoder/cases.tsv oracle/generate.py oracle/rejected.json)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_g2_missing ${_f})
  endif()
endforeach()

# Coordinator-only tests that need no worker lane.
add_test(NAME integration.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g2.py selftest)

if(_lab_g2_missing)
  message(STATUS "integration: G2 blocked, missing: ${_lab_g2_missing}")
  return()
endif()

add_executable(lab_runner runner.cpp)
target_link_libraries(lab_runner PRIVATE lab_contract lab_decoder lab_machine)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(lab_runner PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()

set(_g2 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g2.py
        --runner $<TARGET_FILE:lab_runner>
        --root ${PROJECT_SOURCE_DIR}
        --work ${CMAKE_CURRENT_BINARY_DIR}/g2-work)
add_test(NAME integration.tsv COMMAND ${_g2} tsv)
add_test(NAME integration.review COMMAND ${_g2} review)
add_test(NAME integration.protocol COMMAND ${_g2} protocol)
add_test(NAME integration.g2 COMMAND ${_g2} g2)
add_test(NAME integration.alias COMMAND ${_g2} alias)
add_test(NAME integration.negative COMMAND ${_g2} negative)

# ---------------------------------------------------------------- G3 (contract v0.2)
add_test(NAME integration.v2.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3.py selftest)
set(_lab_g3_missing "")
foreach(_f IN ITEMS decoder/cases_v2.tsv decoder/src/decode_v2.cpp machine/NOTES_V2.md
                    oracle/generate_v2.py oracle/rejected_v2.json)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_g3_missing ${_f})
  endif()
endforeach()
if(_lab_g3_missing)
  message(STATUS "integration: G3 blocked, missing: ${_lab_g3_missing}")
  return()
endif()
add_executable(lab_runner_v2 runner_v2.cpp)
target_link_libraries(lab_runner_v2 PRIVATE lab_contract lab_decoder lab_machine)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(lab_runner_v2 PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
set(_g3 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3.py
        --runner $<TARGET_FILE:lab_runner_v2> --root ${PROJECT_SOURCE_DIR}
        --work ${CMAKE_CURRENT_BINARY_DIR}/g3-work)
foreach(_c IN ITEMS tsv review kernel ssfr negative protocol)
  add_test(NAME integration.v2.${_c} COMMAND ${_g3} ${_c})
endforeach()

# ---------------------------------------------------- g21k external encoder (D-018)
set(_g21k_tsv "${PROJECT_SOURCE_DIR}/research/g21k/fixtures/asm21k_words.tsv")
if(EXISTS "${_g21k_tsv}")
  set(_gx ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g21k_xcheck.py
          --root ${PROJECT_SOURCE_DIR} --work ${CMAKE_CURRENT_BINARY_DIR}/g21k-work)
  add_test(NAME integration.g21k.v1 COMMAND ${_gx} v1 --runner $<TARGET_FILE:lab_runner>)
  add_test(NAME integration.g21k.v2 COMMAND ${_gx} v2 --runner $<TARGET_FILE:lab_runner_v2>)
endif()

# ---------------------------------------------------------------- G3b (contract v0.3, D-019)
add_test(NAME integration.v3.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v3.py selftest)
set(_lab_v3_missing "")
foreach(_f IN ITEMS decoder/cases_v3.tsv decoder/src/decode_v3.cpp machine/NOTES_V3.md
                    oracle/generate_v3.py research/g21k/fixtures/a8_check.tsv)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_v3_missing ${_f})
  endif()
endforeach()
if(_lab_v3_missing)
  message(STATUS "integration: G3b (v0.3) blocked, missing: ${_lab_v3_missing}")
else()
  add_executable(lab_runner_v3 runner_v3.cpp)
  target_link_libraries(lab_runner_v3 PRIVATE lab_contract lab_decoder lab_machine)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(lab_runner_v3 PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  set(_g3v3 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v3.py
          --runner $<TARGET_FILE:lab_runner_v3> --root ${PROJECT_SOURCE_DIR}
          --work ${CMAKE_CURRENT_BINARY_DIR}/g3v3-work)
  foreach(_c IN ITEMS tsv asm ops cond kernels negative protocol)
    add_test(NAME integration.v3.${_c} COMMAND ${_g3v3} ${_c})
  endforeach()
endif()

# ---------------------------------------------------------------- G3c (contract v0.4, D-022)
add_test(NAME integration.v4.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v4.py selftest)
set(_lab_v4_missing "")
foreach(_f IN ITEMS decoder/cases_v4.tsv decoder/src/decode_v4.cpp machine/NOTES_V4.md
                    oracle/generate_v4.py research/g21k/fixtures/v4_words.tsv
                    research/g21k/fixtures/asm21k_words_v4.tsv)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_v4_missing ${_f})
  endif()
endforeach()
if(_lab_v4_missing)
  message(STATUS "integration: G3c (v0.4) blocked, missing: ${_lab_v4_missing}")
else()
  add_executable(lab_runner_v4 runner_v4.cpp)
  target_link_libraries(lab_runner_v4 PRIVATE lab_contract lab_decoder lab_machine)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(lab_runner_v4 PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  set(_g3v4 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v4.py
          --runner $<TARGET_FILE:lab_runner_v4> --root ${PROJECT_SOURCE_DIR}
          --work ${CMAKE_CURRENT_BINARY_DIR}/g3v4-work)
  foreach(_c IN ITEMS tsv asm ops jumps kernels negative protocol v3-ops v3-cond v3-kernels)
    add_test(NAME integration.v4.${_c} COMMAND ${_g3v4} ${_c})
  endforeach()
endif()

# ---------------------------------------------------------------- G3d (contract v0.5, D-023)
add_test(NAME integration.v5.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v5.py selftest)
set(_lab_v5_missing "")
foreach(_f IN ITEMS decoder/cases_v5.tsv decoder/src/decode_v5.cpp machine/NOTES_V5.md
                    oracle/generate_v5.py research/g21k/fixtures/v5_words.tsv
                    research/g21k/fixtures/asm21k_words_v5.tsv research/g21k/fixtures/asm21k_reject_v5.tsv)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_v5_missing ${_f})
  endif()
endforeach()
if(_lab_v5_missing)
  message(STATUS "integration: G3d (v0.5) blocked, missing: ${_lab_v5_missing}")
else()
  add_executable(lab_runner_v5 runner_v5.cpp)
  target_link_libraries(lab_runner_v5 PRIVATE lab_contract lab_decoder lab_machine)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(lab_runner_v5 PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  set(_g3v5 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v5.py
          --runner $<TARGET_FILE:lab_runner_v5> --root ${PROJECT_SOURCE_DIR}
          --work ${CMAKE_CURRENT_BINARY_DIR}/g3v5-work)
  foreach(_c IN ITEMS tsv asm ops jumps kernels negative protocol v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels)
    add_test(NAME integration.v5.${_c} COMMAND ${_g3v5} ${_c})
  endforeach()
endif()

# ---------------------------------------------------------------- G3e (contract v0.6, D-024)
add_test(NAME integration.v6.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v6.py selftest)
set(_lab_v6_missing "")
foreach(_f IN ITEMS decoder/cases_v6.tsv decoder/src/decode_v6.cpp machine/NOTES_V6.md
                    oracle/generate_v6.py research/g21k/fixtures/v6_words.tsv
                    research/g21k/fixtures/asm21k_linked_v6.tsv research/g21k/fixtures/asm21k_reject_v6.tsv)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_v6_missing ${_f})
  endif()
endforeach()
if(_lab_v6_missing)
  message(STATUS "integration: G3e (v0.6) blocked, missing: ${_lab_v6_missing}")
else()
  add_executable(lab_runner_v6 runner_v6.cpp)
  target_link_libraries(lab_runner_v6 PRIVATE lab_contract lab_decoder lab_machine)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(lab_runner_v6 PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  set(_g3v6 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v6.py
          --runner $<TARGET_FILE:lab_runner_v6> --root ${PROJECT_SOURCE_DIR}
          --work ${CMAKE_CURRENT_BINARY_DIR}/g3v6-work)
  foreach(_c IN ITEMS tsv asm branches ops kernels negative protocol v5-ops v5-jumps v5-kernels v5-negative
                      v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels)
    add_test(NAME integration.v6.${_c} COMMAND ${_g3v6} ${_c})
  endforeach()
endif()

# ---------------------------------------------------------------- G3f (contract v0.7, D-025)
add_test(NAME integration.v7.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v7.py selftest)
set(_lab_v7_missing "")
foreach(_f IN ITEMS decoder/cases_v7.tsv decoder/src/decode_v7.cpp machine/NOTES_V7.md
                    oracle/generate_v7.py research/g21k/fixtures/v7_words.tsv
                    research/g21k/fixtures/asm21k_linked_v7.tsv research/g21k/fixtures/asm21k_reject_v7.tsv)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_v7_missing ${_f})
  endif()
endforeach()
if(_lab_v7_missing)
  message(STATUS "integration: G3f (v0.7) blocked, missing: ${_lab_v7_missing}")
else()
  add_executable(lab_runner_v7 runner_v7.cpp)
  target_link_libraries(lab_runner_v7 PRIVATE lab_contract lab_decoder lab_machine)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(lab_runner_v7 PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  set(_g3v7 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v7.py
          --runner $<TARGET_FILE:lab_runner_v7> --root ${PROJECT_SOURCE_DIR}
          --work ${CMAKE_CURRENT_BINARY_DIR}/g3v7-work)
  foreach(_c IN ITEMS tsv asm loops ops kernels negative protocol v6-ops v6-branches v6-kernels v6-negative
                      v5-ops v5-jumps v5-kernels v5-negative v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels)
    add_test(NAME integration.v7.${_c} COMMAND ${_g3v7} ${_c})
  endforeach()
endif()

# ---------------------------------------------------------------- G3g (contract v0.8, D-027)
add_test(NAME integration.v8.selftest
         COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v8.py selftest)
set(_lab_v8_missing "")
foreach(_f IN ITEMS decoder/cases_v8.tsv decoder/src/decode_v8.cpp machine/NOTES_V8.md
                    oracle/generate_v8.py research/g21k/fixtures/v8_words.tsv
                    research/g21k/fixtures/asm21k_linked_v8.tsv research/g21k/fixtures/asm21k_reject_v8.tsv)
  if(NOT EXISTS "${PROJECT_SOURCE_DIR}/${_f}")
    list(APPEND _lab_v8_missing ${_f})
  endif()
endforeach()
if(_lab_v8_missing)
  message(STATUS "integration: G3g (v0.8) blocked, missing: ${_lab_v8_missing}")
else()
  add_executable(lab_runner_v8 runner_v8.cpp)
  target_link_libraries(lab_runner_v8 PRIVATE lab_contract lab_decoder lab_machine)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(lab_runner_v8 PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  set(_g3v8 ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/g3v8.py
          --runner $<TARGET_FILE:lab_runner_v8> --root ${PROJECT_SOURCE_DIR}
          --work ${CMAKE_CURRENT_BINARY_DIR}/g3v8-work)
  foreach(_c IN ITEMS tsv asm ops kernels negative protocol v7-loops v7-ops v7-kernels v7-negative
                      v6-ops v6-branches v6-kernels v6-negative v5-ops v5-jumps v5-kernels v5-negative
                      v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels)
    add_test(NAME integration.v8.${_c} COMMAND ${_g3v8} ${_c})
  endforeach()
endif()

# D-028: lab encoder/assembler round trip against the lab decoder (coordinator).
if(TARGET lab_assembler AND TARGET lab_decoder)
  add_executable(integration_asm_roundtrip asm_roundtrip.cpp)
  target_link_libraries(integration_asm_roundtrip PRIVATE lab_decoder lab_assembler)
  target_compile_options(integration_asm_roundtrip PRIVATE -Wall -Wextra -Werror)
  set(_d ${PROJECT_SOURCE_DIR}/decoder)
  add_test(NAME integration.asm.roundtrip COMMAND integration_asm_roundtrip
           ${_d}/cases_v3.tsv ${_d}/cases_v4.tsv ${_d}/cases_v5.tsv ${_d}/cases_v6.tsv ${_d}/cases_v7.tsv ${_d}/cases_v8.tsv)
endif()

# A8 three-way check: lab assembler vs lab machine vs oracle rows (coordinator).
if(TARGET lab-asm AND TARGET lab_machine AND TARGET lab_decoder AND EXISTS "${PROJECT_SOURCE_DIR}/oracle/a8/quant.tsv")
  add_executable(integration_a8_threeway a8_threeway.cpp)
  target_link_libraries(integration_a8_threeway PRIVATE lab_machine lab_decoder lab_contract)
  target_compile_options(integration_a8_threeway PRIVATE -Wall -Wextra -Werror)
  add_test(NAME integration.a8.threeway
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/a8_threeway.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_a8_threeway>)
endif()

# G3h (contract v0.9, D-029): coordinator three-way checks through integration/v9probe.
if(TARGET lab_assembler AND TARGET lab_machine AND EXISTS "${PROJECT_SOURCE_DIR}/machine/execute_v9.cpp"
   AND EXISTS "${PROJECT_SOURCE_DIR}/oracle/generate_v9.py" AND EXISTS "${PROJECT_SOURCE_DIR}/research/g21k/fixtures/v9_words.tsv")
  add_executable(integration_v9probe v9probe.cpp)
  target_link_libraries(integration_v9probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_options(integration_v9probe PRIVATE -Wall -Wextra -Werror)
  foreach(_c IN ITEMS asm ops kernels)
    add_test(NAME integration.v9.${_c}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v9.py ${_c}
                     --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v9probe>
                     --probe13 $<TARGET_FILE:integration_v13probe>)
  endforeach()
endif()

# G3i (contract v0.10, D-030): coordinator three-way checks through integration/v10probe.
if(TARGET lab_assembler AND TARGET lab_machine AND EXISTS "${PROJECT_SOURCE_DIR}/machine/execute_v10.cpp"
   AND EXISTS "${PROJECT_SOURCE_DIR}/oracle/generate_v10.py" AND EXISTS "${PROJECT_SOURCE_DIR}/research/g21k/fixtures/v10_words.tsv")
  add_executable(integration_v11probe v11probe.cpp)
  target_link_libraries(integration_v11probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_options(integration_v11probe PRIVATE -Wall -Wextra -Werror)
  add_executable(integration_v12probe v12probe.cpp)  # D-039 (lab::v12, machine lane)
  target_link_libraries(integration_v12probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_options(integration_v12probe PRIVATE -Wall -Wextra -Werror)
  if(TARGET lab_decoder)
    add_executable(integration_v13probe v13probe.cpp)  # D-042 (lab::v13: machine, decoder, assembler lanes)
    target_link_libraries(integration_v13probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
    target_compile_options(integration_v13probe PRIVATE -Wall -Wextra -Werror)
    add_executable(integration_v14probe v14probe.cpp)  # D-044 (lab::v14: machine lane; types and decode v0.13)
    target_link_libraries(integration_v14probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
    target_compile_options(integration_v14probe PRIVATE -Wall -Wextra -Werror)
    add_executable(integration_v15probe v15probe.cpp)  # D-046 (lab::v15: machine lane; types and decode v0.13)
    target_link_libraries(integration_v15probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
    target_compile_options(integration_v15probe PRIVATE -Wall -Wextra -Werror)
    add_executable(integration_v16probe v16probe.cpp)  # D-051 (lab::v16: machine, decoder, assembler lanes; real decoder)
    target_link_libraries(integration_v16probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
    target_compile_options(integration_v16probe PRIVATE -Wall -Wextra -Werror)
    add_executable(integration_v17probe v17probe.cpp)  # D-053 (lab::v17: machine, decoder, assembler lanes; real decoder)
    target_link_libraries(integration_v17probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
    target_compile_options(integration_v17probe PRIVATE -Wall -Wextra -Werror)
  endif()
  add_executable(integration_v10probe v10probe.cpp)
  target_link_libraries(integration_v10probe PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_options(integration_v10probe PRIVATE -Wall -Wextra -Werror)
  foreach(_c IN ITEMS asm ops kernels)
    add_test(NAME integration.v10.${_c}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v10.py ${_c}
                     --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v10probe>
                     --probe13 $<TARGET_FILE:integration_v13probe>)
  endforeach()
endif()

# A8 v0.9 three-way check (coordinator): lab-asm words = asm21k words, lab::v9::run = oracle lab.a8v9.v1.
if(TARGET lab-asm AND TARGET integration_v9probe AND EXISTS "${PROJECT_SOURCE_DIR}/oracle/a8v9/rows.json"
   AND EXISTS "${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/expected/asm21k_words_v9.tsv")
  add_test(NAME integration.a8v9.threeway
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/a8v9_threeway.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v9probe>)
endif()

# A8 v0.10 three-way check (coordinator): lab-asm words = asm21k words, lab::v10::run = oracle lab.a8v10.v1.
if(TARGET lab-asm AND TARGET integration_v10probe AND EXISTS "${PROJECT_SOURCE_DIR}/oracle/a8v10/rows.json"
   AND EXISTS "${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/expected/asm21k_words_v10.tsv")
  add_test(NAME integration.a8v10.threeway
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/a8v10_threeway.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v10probe>)
endif()

# G4p (D-031, MODULE-PACKAGING §5/§6): lab.obj.v1 against asm21k COFF relocation tables (research/g21k).
if(TARGET lab-asm AND EXISTS "${PROJECT_SOURCE_DIR}/research/g21k/fixtures/reloc_kmod_relocs.tsv")
  file(GLOB _g4_kmod_s RELATIVE ${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/expected/module
       CONFIGURE_DEPENDS ${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/expected/module/*.s)
  list(SORT _g4_kmod_s)
  list(TRANSFORM _g4_kmod_s REPLACE "\\.s$" "")
  list(JOIN _g4_kmod_s "," _g4_kmod)
  add_test(NAME integration.g4.reloc.synthetic
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g4_reloc.py $<TARGET_FILE:lab-asm>
                   ${PROJECT_SOURCE_DIR}/research/g21k/fixtures/reloc ${PROJECT_SOURCE_DIR}/research/g21k/fixtures reloc_g4
                   r01_extern_data,r02_extern_jump,r05_module_shape,x14_type9_pcrel)  # x14: v0.13 B1 (D-042)
  add_test(NAME integration.g4.reloc.kmod
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g4_reloc.py $<TARGET_FILE:lab-asm>
                   ${PROJECT_SOURCE_DIR}/experimental/llvm-sharc/expected/module ${PROJECT_SOURCE_DIR}/research/g21k/fixtures reloc_kmod
                   ${_g4_kmod})
endif()

# G4p (D-031, MODULE-PACKAGING §5): relocated kernel modules on lab::v10 against the oracle rows.
# With LAB_SNDPULSAR_DIR set, link_image runs both loaders (re-implemented and upstream host-only) and requires agreement.
if(TARGET lab-asm AND TARGET integration_v10probe AND EXISTS "${PROJECT_SOURCE_DIR}/module/kernels/modules.tsv")
  add_test(NAME integration.g4.exec
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g4_exec.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v10probe> ${CMAKE_CURRENT_BINARY_DIR}/g4_exec
                   "${LAB_SNDPULSAR_DIR}")
  add_test(NAME integration.g4.exec.negative
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g4_exec.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v10probe> ${CMAKE_CURRENT_BINARY_DIR}/g4_exec_neg
                   "" --corrupt)
  set_tests_properties(integration.g4.exec integration.g4.exec.negative PROPERTIES TIMEOUT 900)
endif()

# Studio kit (D-032): offline rehearsal of T0/T1/T2 against a mock pulsard; T0 uses the read-only clone of the
# owner's snd-pulsar fork (LAB_SNDPULSAR_FORK_DIR = the checkout, as in module/) host-only. Skips (77) without it.
set(LAB_SNDPULSAR_FORK_DIR "$ENV{LAB_SNDPULSAR_FORK_DIR}" CACHE PATH "snd-pulsar fork checkout (kit pin f13e583, D-052; earlier pins 739a2a6, 6a1f116)")
set(_fork_tools "")
if(LAB_SNDPULSAR_FORK_DIR)
  set(_fork_tools "${LAB_SNDPULSAR_FORK_DIR}/tools")
endif()
# The kits of rounds <= 6 and T2/T2b rebuild as recorded, at driver pin 739a2a6 (build_kit.FORK_COMMIT): their
# rehearsals and guards take the tools of that checkout (D-052). Round 7 takes LAB_SNDPULSAR_FORK_DIR (f13e583).
set(LAB_SNDPULSAR_FORK_DIR_OLD "$ENV{LAB_SNDPULSAR_FORK_DIR_OLD}" CACHE PATH "snd-pulsar fork checkout at 739a2a6 (earlier kit pin)")
set(_fork_tools_old "")
if(LAB_SNDPULSAR_FORK_DIR_OLD)
  set(_fork_tools_old "${LAB_SNDPULSAR_FORK_DIR_OLD}/tools")
endif()
# Round 11 (D-055 M2) is pinned to 53ea7cdb (f13e583 plus `poke`): its rehearsals and guards take the tools of that
# checkout (LAB_SNDPULSAR_FORK_DIR_R11) and skip (77) without it.
set(LAB_SNDPULSAR_FORK_DIR_R11 "$ENV{LAB_SNDPULSAR_FORK_DIR_R11}" CACHE PATH "snd-pulsar fork checkout at 53ea7cdb (round 11 pin)")
set(_fork_tools_r11 "")
if(LAB_SNDPULSAR_FORK_DIR_R11)
  set(_fork_tools_r11 "${LAB_SNDPULSAR_FORK_DIR_R11}/tools")
endif()
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET lab_module_encode)
  foreach(_mode IN ITEMS "" corrupt nomove)
    if(_mode STREQUAL "")
      set(_name integration.studio_kit.rehearsal)
      set(_flag "")
    else()
      set(_name integration.studio_kit.rehearsal.${_mode})
      set(_flag --${_mode})
    endif()
    add_test(NAME ${_name}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_${_mode}rehearsal ${_flag})
    set_tests_properties(${_name} PROPERTIES TIMEOUT 600 SKIP_RETURN_CODE 77)
  endforeach()
endif()

# Studio T2 result 2026-12-28 (OBS): RND32 finding pinned with an independent exact model (no build targets needed).
add_test(NAME integration.studio.t2.rnd32
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rnd32_check.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t2-20261228-182048.tsv)

# Contract v0.11 acceptance (D-033): studio T2 rows replayed through the kit modules on lab::v11.
if(TARGET lab-asm AND TARGET integration_v11probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio.t2.replay_v11
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/replay_v11.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v11probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t2-20261228-182048.tsv ${CMAKE_CURRENT_BINARY_DIR}/replay_v11)
  set_tests_properties(integration.studio.t2.replay_v11 PROPERTIES TIMEOUT 600)
endif()

# G3j (contract v0.11, D-033): three-way checks through integration/v11probe, and the oracle's blind studio check.
if(TARGET lab-asm AND TARGET integration_v11probe)
  foreach(_c IN ITEMS ops asm)
    add_test(NAME integration.v11.${_c}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v11.py ${_c}
                     --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v11probe>
                     --probe13 $<TARGET_FILE:integration_v13probe>)
  endforeach()
  add_test(NAME integration.a8v11.threeway
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/a8v11_threeway.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v11probe>)
  set_tests_properties(integration.v11.ops integration.v11.asm integration.a8v11.threeway PROPERTIES TIMEOUT 900)
endif()
add_test(NAME integration.studio.t2.oracle_blind
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/oracle_blind_check.py ${PROJECT_SOURCE_DIR})

# T2b kit (D-033): rehearsal with the mock running modules on lab::v11 at MODE1 = 0, and the wrong-mode control.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v11probe AND TARGET lab_module_encode)
  foreach(_mode IN ITEMS "" wrongmode)
    if(_mode STREQUAL "")
      set(_name integration.studio_kit.t2b.rehearsal)
    else()
      set(_name integration.studio_kit.t2b.rehearsal.${_mode})
    endif()
    add_test(NAME ${_name}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t2b${_mode}
                     --t2b $<TARGET_FILE:integration_v11probe> $<$<STREQUAL:${_mode},wrongmode>:--wrongmode>)
    set_tests_properties(${_name} PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  endforeach()
endif()

# Studio T2b result 2026-12-28 (OBS, D-033): MODE1 read on the card, fresh rows replayed on lab::v11 and the exact model.
add_test(NAME integration.studio.t2b.mode1
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/mode1_check.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/mode1-20261228-205414.tsv 000014fc)
add_test(NAME integration.studio.t2b.rnd32
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rnd32_check.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t2b-20261228-204616.tsv)
if(TARGET lab-asm AND TARGET integration_v11probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio.t2b.replay_v11
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/replay_v11.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v11probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t2b-20261228-204616.tsv ${CMAKE_CURRENT_BINARY_DIR}/replay_v11_t2b --t2b)
  set_tests_properties(integration.studio.t2b.replay_v11 PROPERTIES TIMEOUT 900)
endif()

# T3 kit round 1 (D-036): rehearsal with the mock running probe modules on lab::v11 at the card's MODE1.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v11probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio_kit.t3.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3 --t3 $<TARGET_FILE:integration_v11probe>)
  set_tests_properties(integration.studio_kit.t3.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()

# Studio T3 round 1 result 2026-12-28 (OBS, D-036): an independent observation model must reproduce all 47 rows,
# and five alternative readings must each miss at least one.
add_test(NAME integration.studio.t3.model
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3_model.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3-20261228-224105.tsv)

# T3 kit round 2 (D-038): rehearsal of the control-flow, float-tie and DAG probes on lab::v11 at the card's MODE1.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v11probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio_kit.t3r2.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r2 --t3 $<TARGET_FILE:integration_v11probe> t3r2)
  set_tests_properties(integration.studio_kit.t3r2.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()

# T3 kit round 3 (D-040): flag and form probes (lab-asm --probe-ext); only the control module is judged.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v11probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio_kit.t3r3.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r3 --t3 $<TARGET_FILE:integration_v11probe> t3r3)
  set_tests_properties(integration.studio_kit.t3r3.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  add_test(NAME integration.studio_kit.t3r4.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r4 --t3 $<TARGET_FILE:integration_v11probe> t3r4)
  set_tests_properties(integration.studio_kit.t3r4.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  # T3 kit round 5 (D-045): interrupt registers read-only (P1 extended), MVS of a written product.
  add_test(NAME integration.studio_kit.t3r5.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r5 --t3 $<TARGET_FILE:integration_v11probe> t3r5)
  set_tests_properties(integration.studio_kit.t3r5.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  # T3 kit round 6 (D-049): gate_hyst (sharc-kc, judged stateful sequence), SSFR edges, BTST flags.
  add_test(NAME integration.studio_kit.t3r6.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r6 --t3 $<TARGET_FILE:integration_v11probe> t3r6)
  set_tests_properties(integration.studio_kit.t3r6.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  add_test(NAME integration.studio_kit.t3r6.guards
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r6_guards.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_old}" $<TARGET_FILE:integration_v11probe> ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r6_guards)
  set_tests_properties(integration.studio_kit.t3r6.guards PROPERTIES TIMEOUT 600 SKIP_RETURN_CODE 77)
  # T3 round 5 run 2026-12-30 (D-045): the conclusions of HARDWARE-VALIDATION.md, checked on the observed table.
  add_test(NAME integration.studio.t3r5run.facts
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r5_facts.py
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r5-20261230-121854.tsv)
endif()

# T3 round 2 results (D-038, OBS): the observation model must reproduce every row and rule out each alternative.
add_test(NAME integration.studio.t3r2.model
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r2_model.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r2-20261229-094758.tsv)

# T3 round 3 results (D-040, OBS 2026-12-29 14:21): the flag probes on lab::v12, and the form-probe rules.
if(TARGET lab-asm AND TARGET integration_v12probe)
  add_test(NAME integration.studio.t3r3.flags
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v12probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r3-20261229-142157.tsv)
  set_tests_properties(integration.studio.t3r3.flags PROPERTIES TIMEOUT 600)
endif()
add_test(NAME integration.studio.t3r3.model
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_model.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r3-20261229-142157.tsv)

# Contract v0.13 (D-042): lab.v13ops.v1 rows and programs through lab::v13, lab-asm against lab::v13::decode, and the
# T3 round 3 flag probes replayed on lab::v13 (MM-002 fixed: no flag difference may remain).
if(TARGET integration_v13probe AND TARGET lab-asm)
  foreach(_c IN ITEMS ops asm)
    add_test(NAME integration.v13.${_c}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v13.py ${_c}
                     --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v13probe>)
  endforeach()
  add_test(NAME integration.studio.t3r3.flags_v13
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v13probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r3-20261229-142157.tsv --contract 13)
  set_tests_properties(integration.v13.ops integration.v13.asm integration.studio.t3r3.flags_v13 PROPERTIES TIMEOUT 900)
  # T3 round 4 (D-043): the draft-kit run 20261229-173158 replayed on lab::v13 (shifter/zero-sum flags; t4_condl).
  add_test(NAME integration.studio.t3r4.flags_v13
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v13probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r4draft-20261229-173158.tsv --contract 13 --round t3r4)
  add_test(NAME integration.studio.t3r4run.flags_v13
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v13probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r4-20261229-192501.tsv --contract 13 --round t3r4)
  if(TARGET lab_module_encode AND TARGET integration_v10probe AND TARGET integration_v11probe)
    add_test(NAME integration.studio.t3r4.condl_v13
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r4_condl.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     $<TARGET_FILE:integration_v11probe> $<TARGET_FILE:integration_v13probe>
                     ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r4draft-20261229-173158.tsv
                     ${CMAKE_CURRENT_BINARY_DIR}/studio_t3r4_condl)
    add_test(NAME integration.studio.t3r4run.condl_v13
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r4_condl.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     $<TARGET_FILE:integration_v11probe> $<TARGET_FILE:integration_v13probe>
                     ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r4-20261229-192501.tsv
                     ${CMAKE_CURRENT_BINARY_DIR}/studio_t3r4run_condl)
    set_tests_properties(integration.studio.t3r4.condl_v13 integration.studio.t3r4run.condl_v13 PROPERTIES TIMEOUT 900)
  endif()
  set_tests_properties(integration.studio.t3r4.flags_v13 integration.studio.t3r4run.flags_v13 PROPERTIES TIMEOUT 900)
endif()

# Contract v0.14 (D-044): lab.v14ops.v1 through lab::v14, and the T3 round 3/4 records replayed on lab::v14
# (round 4: no flag may stay unknown).
if(TARGET integration_v14probe AND TARGET lab-asm)
  set(_obs ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed)
  add_test(NAME integration.v14.ops
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v13.py ops --contract 14
                   --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v14probe>)
  add_test(NAME integration.studio.t3r3.flags_v14
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v14probe> ${_obs}/t3r3-20261229-142157.tsv --contract 14)
  add_test(NAME integration.studio.t3r4.flags_v14
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v14probe> ${_obs}/t3r4draft-20261229-173158.tsv
                   --contract 14 --round t3r4)
  add_test(NAME integration.studio.t3r4run.flags_v14
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v14probe> ${_obs}/t3r4-20261229-192501.tsv
                   --contract 14 --round t3r4)
  set(_t14 integration.v14.ops integration.studio.t3r3.flags_v14 integration.studio.t3r4.flags_v14
           integration.studio.t3r4run.flags_v14)
  if(TARGET lab_module_encode AND TARGET integration_v10probe AND TARGET integration_v11probe)
    add_test(NAME integration.studio.t3r4run.condl_v14
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r4_condl.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     $<TARGET_FILE:integration_v11probe> $<TARGET_FILE:integration_v14probe> ${_obs}/t3r4-20261229-192501.tsv
                     ${CMAKE_CURRENT_BINARY_DIR}/studio_t3r4run_condl_v14 --contract 14)
    list(APPEND _t14 integration.studio.t3r4run.condl_v14)
  endif()
  set_tests_properties(${_t14} PROPERTIES TIMEOUT 900)
endif()

# Contract v0.15 (D-046): the T3 round 3/4/5 records replayed on lab::v15 (H1: written overflowing products run)
if(TARGET integration_v15probe AND TARGET lab-asm)
  set(_obs ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed)
  add_test(NAME integration.studio.t3r3.flags_v15
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v15probe> ${_obs}/t3r3-20261229-142157.tsv --contract 15)
  add_test(NAME integration.studio.t3r4run.flags_v15
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v15probe> ${_obs}/t3r4-20261229-192501.tsv
                   --contract 15 --round t3r4)
  add_test(NAME integration.studio.t3r5run.flags_v15
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v15probe> ${_obs}/t3r5-20261230-121854.tsv
                   --contract 15 --round t3r5)
  add_test(NAME integration.v15.ops
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v13.py ops --contract 15
                   --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v15probe>)
  set_tests_properties(integration.v15.ops integration.studio.t3r3.flags_v15 integration.studio.t3r4run.flags_v15
                       integration.studio.t3r5run.flags_v15 PROPERTIES TIMEOUT 900)
endif()

# Contract v0.16 (D-051): lab.v16ops.v1 and the T3 round 3-6 records replayed on lab::v16 (S1 SSFR (b)/(c), SZ / NOT SZ,
# sz known only after BTST)
if(TARGET integration_v16probe AND TARGET lab-asm)
  set(_obs ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed)
  set(_cmp ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r3_compare.py ${PROJECT_SOURCE_DIR}
           $<TARGET_FILE:lab-asm> $<TARGET_FILE:integration_v16probe>)
  add_test(NAME integration.studio.t3r3.flags_v16 COMMAND ${_cmp} ${_obs}/t3r3-20261229-142157.tsv --contract 16)
  add_test(NAME integration.studio.t3r4run.flags_v16 COMMAND ${_cmp} ${_obs}/t3r4-20261229-192501.tsv --contract 16 --round t3r4)
  add_test(NAME integration.studio.t3r5run.flags_v16 COMMAND ${_cmp} ${_obs}/t3r5-20261230-121854.tsv --contract 16 --round t3r5)
  add_test(NAME integration.studio.t3r6run.flags_v16 COMMAND ${_cmp} ${_obs}/t3r6-20261230-205816.tsv --contract 16 --round t3r6)
  add_test(NAME integration.v16.ops
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v13.py ops --contract 16
                   --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v16probe>)
  add_test(NAME integration.studio.t3r6run.facts
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r6_facts.py ${_obs}/t3r6-20261230-205816.tsv)
  set_tests_properties(integration.v16.ops integration.studio.t3r3.flags_v16 integration.studio.t3r4run.flags_v16
                       integration.studio.t3r5run.flags_v16 integration.studio.t3r6run.flags_v16 PROPERTIES TIMEOUT 900)
endif()

# Contract v0.17 (D-053): lab.v17ops.v1 through lab::v17 (MODE1 load, BIT SET / CLR MODE1, settling), the corpus words
# through lab::v17::decode and encode, and the RND32 sequence guard through lab-asm --contract 17.
if(TARGET integration_v17probe AND TARGET lab-asm)
  add_test(NAME integration.v17.ops
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v13.py ops --contract 17
                   --root ${PROJECT_SOURCE_DIR} --probe $<TARGET_FILE:integration_v17probe> --lab-asm $<TARGET_FILE:lab-asm>)
  set_tests_properties(integration.v17.ops PROPERTIES TIMEOUT 900)
endif()

# T3 round 7 (D-052): the facts of the card run, with a mutation check. No flags replay: no round 7 module stores ASTAT,
# and the judged words were already checked against lab::v16 when the kit was built.
add_test(NAME integration.studio.t3r7run.facts
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r7_facts.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r7-20261231-124049.tsv --mutations)
add_test(NAME integration.studio.t3r7run.facts_run2
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r7_facts.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r7-20261231-130926.tsv --mutations)
add_test(NAME integration.studio.t3r7run.xdsp_facts
         COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r7_xdsp_facts.py
                 ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t3r7-xdsp-20261231-130942.tsv --mutations)

# Contract v0.12 (D-039): the T3 observed tables and the T2 table replayed on lab::v12.
if(TARGET lab-asm AND TARGET integration_v11probe AND TARGET integration_v12probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio.t3.replay_v12
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/replay_t3_v12.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v11probe>
                   $<TARGET_FILE:integration_v12probe> ${CMAKE_CURRENT_BINARY_DIR}/replay_t3_v12)
  add_test(NAME integration.studio.t2.replay_v12
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/replay_v11.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v12probe>
                   ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/observed/t2-20261228-182048.tsv ${CMAKE_CURRENT_BINARY_DIR}/replay_t2_v12)
  set_tests_properties(integration.studio.t3.replay_v12 integration.studio.t2.replay_v12 PROPERTIES TIMEOUT 900)
endif()

# Contract v0.12 (D-039): every lab.v12ops.v1 oracle row through lab::v12 (integration/v12probe).
if(TARGET integration_v12probe AND TARGET integration_v11probe)
  add_test(NAME integration.v12.ops
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/g3v12.py ops --root ${PROJECT_SOURCE_DIR}
                   --probe $<TARGET_FILE:integration_v12probe> --probe11 $<TARGET_FILE:integration_v11probe>)
  set_tests_properties(integration.v12.ops PROPERTIES TIMEOUT 900)
endif()

# D-040: lab-asm --probe-ext (assembler lane, from the TR) against asm21k observations (g21k lane).
if(TARGET lab-asm)
  add_test(NAME integration.probeext.asm
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/probeext_asm.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm>)
endif()

# Corpus tooling (D-041): the decode helper and a synthetic test. No vendor file is read by any test.
if(TARGET lab_decoder AND TARGET lab_contract)
  add_executable(integration_corpus_decode corpus/corpus_decode.cpp)
  target_link_libraries(integration_corpus_decode PRIVATE lab_decoder lab_contract)
  target_compile_options(integration_corpus_decode PRIVATE -Wall -Wextra -Werror)
  add_test(NAME integration.corpus.tools
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/corpus/tests/test_corpus.py
                   $<TARGET_FILE:integration_corpus_decode> ${CMAKE_CURRENT_BINARY_DIR}/corpus_test)
endif()

# T3 kit round 7 (D-052, DRAFT until reviewed): BTST + IF SZ / IF NOT SZ on the card (sharc-kc bitgate and trigmask,
# steady-state rows on lab::v16 = t3r7_model; t7_sz), and the DSP 3 -> DSP 4 sync-slot step (xdsp: value and latency
# from traces). The rehearsal runs the mock on lab::v16 with sz unknown at entry; the guards test the kit's judging
# functions (ASTAT halves mask, driver line, running-driver check, cross-DSP trace rules) and the builder's stops on
# mutated inputs.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v16probe AND TARGET lab_module_encode)
  add_test(NAME integration.studio_kit.t3r7.rehearsal
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r7 --t3 $<TARGET_FILE:integration_v16probe> t3r7)
  set_tests_properties(integration.studio_kit.t3r7.rehearsal PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  # negative: every peeked output word corrupted; every module with judged rows must fail t3, xdsp its constant peeks
  add_test(NAME integration.studio_kit.t3r7.rehearsal.negative
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r7_neg --t3 $<TARGET_FILE:integration_v16probe> t3r7
                   --corrupt)
  set_tests_properties(integration.studio_kit.t3r7.rehearsal.negative PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  add_test(NAME integration.studio_kit.t3r7.guards
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r7_guards.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools}" $<TARGET_FILE:integration_v16probe> ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r7_guards)
  set_tests_properties(integration.studio_kit.t3r7.guards PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()

# T3 kit round 8 (D-053): per-module RND32 on the card. --contract 17 float kernels judged against
# t3r8_model M24 (host IEEE single) and lab::v17, --contract 16 controls against M32 (the card's RND32 = 0), and the
# rnd32 chain step on DSP 3 (MODE1 restore, read back by labmode1; nesting recorded only). The rehearsal runs the
# mock on lab::v17; .negative corrupts every peeked word; .leak lets RND32 stay set after a module that sets it (the
# chain must name the no-restore words); .reorder makes every load the chain start (rnd32's _firstsync order check
# must fail); .sigint sends Ctrl-C (once, and twice) at 10 points before the end of t3 and of rnd32 with slow mock
# replies: every trial must end aborted by Ctrl-C with RESULT FAIL and DSP 3 empty (review S1, B1); the guards test
# the model against the T2 card data, the rows generator, the judging functions and the builder's stops on mutated
# inputs.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v17probe AND TARGET lab_module_encode)
  foreach(_v IN ITEMS rehearsal rehearsal.negative rehearsal.leak rehearsal.reorder rehearsal.sigint)
    set(_flag "")
    if(_v STREQUAL "rehearsal.negative")
      set(_flag "--corrupt")
    elseif(_v STREQUAL "rehearsal.leak")
      set(_flag "--leak")
    elseif(_v STREQUAL "rehearsal.reorder")
      set(_flag "--reorder")
    elseif(_v STREQUAL "rehearsal.sigint")
      set(_flag "--sigint")
    endif()
    add_test(NAME integration.studio_kit.t3r8.${_v}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     "${_fork_tools}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r8_${_v}
                     --t3 $<TARGET_FILE:integration_v17probe> t3r8 ${_flag})
    set_tests_properties(integration.studio_kit.t3r8.${_v} PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
  endforeach()
  add_test(NAME integration.studio_kit.t3r8.guards
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r8_guards.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools}" $<TARGET_FILE:integration_v17probe> ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r8_guards)
  set_tests_properties(integration.studio_kit.t3r8.guards PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()

# T3 kit round 9 (async_in, module/ASYNC-PADS.md phase 1; DSP 3 only, no cross-DSP wire): t3 rows of kasync and
# asyncgain against t3r9_model and lab::v17 with 1-word async cells, and the async step: C1 (a host `set` of an
# async_in word reaches the module whole: every traced sample is a whole word of the sequence, in order) and C3 (no
# host MIDI message lost through midiclk: peeked counts and traced ticks/pulse). The rehearsal runs the mock with a
# trace ring (MOCK_RING); .negative corrupts every peeked word; .tear lets every async set show one half-new word (C1
# must name torn words, C3 still passes); .drop loses every 5th async set (C3 must show the lost messages, also when
# paced); .coalesce applies back-to-back sets two at a time (the full-rate C3 phases fail, named ambiguous, the paced
# phase passes; review S1); .sigint
# sends Ctrl-C at 10 points of t3 and of async with slow replies (RESULT FAIL, DSP 3 empty, as round 8's B1 rule); the
# guards test the model, the committed rows and plan, the judging functions and the builder's stops on mutated inputs.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v17probe AND TARGET lab_module_encode)
  foreach(_v IN ITEMS rehearsal rehearsal.negative rehearsal.tear rehearsal.drop rehearsal.coalesce rehearsal.sigint)
    set(_flag "")
    if(_v STREQUAL "rehearsal.negative")
      set(_flag "--corrupt")
    elseif(_v STREQUAL "rehearsal.tear")
      set(_flag "--tear-async")
    elseif(_v STREQUAL "rehearsal.drop")
      set(_flag "--drop")
    elseif(_v STREQUAL "rehearsal.coalesce")
      set(_flag "--coalesce")
    elseif(_v STREQUAL "rehearsal.sigint")
      set(_flag "--sigint")
    endif()
    add_test(NAME integration.studio_kit.t3r9.${_v}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     "${_fork_tools}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r9_${_v}
                     --t3 $<TARGET_FILE:integration_v17probe> t3r9 ${_flag})
    set_tests_properties(integration.studio_kit.t3r9.${_v} PROPERTIES TIMEOUT 1200 SKIP_RETURN_CODE 77)
  endforeach()
  add_test(NAME integration.studio_kit.t3r9.guards
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r9_guards.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools}" $<TARGET_FILE:integration_v17probe> ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r9_guards)
  set_tests_properties(integration.studio_kit.t3r9.guards PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()

# T3 kit round 10 (output pairs, module/OUTPUT-PAIRS.md s.6, D-055; DSP 3 only, same-DSP wires only): the pairs step
# loads a reader before and after kout3 on DSP 3, with the default layout (run A: the reader before alternates between
# the neighbours' words) and with --output-pairs (run B: only its own output, 2 samples old); the reader after is run C
# (2c). The rehearsal runs the mock with same-DSP wires (MOCK_DMALLOC) and checks every request the step sends;
# .negative makes every wired read see the writer's I7 = 0 word (both runs must fail); .sigint sends Ctrl-C at 10
# points of the pairs step; .premise_abort breaks run A's wiring premise and refuses its writer's unload (the step must
# stop before run B: DSP3 not at baseline, RESULT FAIL, no run B module loaded; review S1); the guards test the model against s.6, pairs_judge, pair_pad, the request guard and the
# builder's stops on mutated inputs.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v17probe AND TARGET lab_module_encode)
  foreach(_v IN ITEMS rehearsal rehearsal.negative rehearsal.sigint rehearsal.premise_abort)
    set(_flag "")
    if(_v STREQUAL "rehearsal.negative")
      set(_flag "--corrupt")
    elseif(_v STREQUAL "rehearsal.premise_abort")
      set(_flag "--premise-abort")
    elseif(_v STREQUAL "rehearsal.sigint")
      set(_flag "--sigint")
    endif()
    add_test(NAME integration.studio_kit.t3r10.${_v}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     "${_fork_tools}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r10_${_v}
                     --t3 $<TARGET_FILE:integration_v17probe> t3r10 ${_flag})
    set_tests_properties(integration.studio_kit.t3r10.${_v} PROPERTIES TIMEOUT 1200 SKIP_RETURN_CODE 77)
  endforeach()
  add_test(NAME integration.studio_kit.t3r10.guards
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r10_guards.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools}" $<TARGET_FILE:integration_v17probe> ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r10_guards)
  set_tests_properties(integration.studio_kit.t3r10.guards PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()

# T3 kit round 11 (D-055 M2, driver pin 53ea7cdb; DSP 3 only): the m2 step loads calibration modules of known header
# cycles one at a time on DSP 3, clears _tcount (DM 0xC40D) with the one poke the kit may send and reads it back. The
# rehearsal runs the mock with poke (MOCK_POKE) and checks every request the step sends and the offline fit;
# .negative loses every clear (the judged states must fail); .lost_clear loses every 2nd (must pass with retries);
# .bset_extra charges one more cycle per BIT SET (must pass, the fit must show it); .nopoke is a daemon without poke
# (preflight and m2 fail, nothing sent); .stuck refuses an unload (the step stops there); .sigint sends Ctrl-C at 10
# points; the guards test the sources, the plan, the pre-send poke guard, the request guard, the clear loop, the fit
# and the builder's stops on mutated inputs.
if(TARGET lab-asm AND TARGET integration_v10probe AND TARGET integration_v17probe AND TARGET lab_module_encode)
  foreach(_v IN ITEMS rehearsal rehearsal.negative rehearsal.lost_clear rehearsal.bset_extra rehearsal.nopoke
                      rehearsal.stuck rehearsal.sigint)
    set(_flag "")
    if(_v STREQUAL "rehearsal.negative")
      set(_flag "--corrupt")
    elseif(_v STREQUAL "rehearsal.lost_clear")
      set(_flag "--lost-clear")
    elseif(_v STREQUAL "rehearsal.bset_extra")
      set(_flag "--bset-extra")
    elseif(_v STREQUAL "rehearsal.nopoke")
      set(_flag "--nopoke")
    elseif(_v STREQUAL "rehearsal.stuck")
      set(_flag "--stuck")
    elseif(_v STREQUAL "rehearsal.sigint")
      set(_flag "--sigint")
    endif()
    add_test(NAME integration.studio_kit.t3r11.${_v}
             COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/rehearse.py ${PROJECT_SOURCE_DIR}
                     $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                     "${_fork_tools_r11}" ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r11_${_v}
                     --t3 $<TARGET_FILE:integration_v17probe> t3r11 ${_flag})
    set_tests_properties(integration.studio_kit.t3r11.${_v} PROPERTIES TIMEOUT 1200 SKIP_RETURN_CODE 77)
  endforeach()
  add_test(NAME integration.studio_kit.t3r11.guards
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/studio_kit/t3r11_guards.py ${PROJECT_SOURCE_DIR}
                   $<TARGET_FILE:lab-asm> $<TARGET_FILE:lab_module_encode> $<TARGET_FILE:integration_v10probe>
                   "${_fork_tools_r11}" $<TARGET_FILE:integration_v17probe> ${CMAKE_CURRENT_BINARY_DIR}/studio_kit_t3r11_guards)
  set_tests_properties(integration.studio_kit.t3r11.guards PROPERTIES TIMEOUT 900 SKIP_RETURN_CODE 77)
endif()
