# SHARC Lab g21k research lane: offline checks of the committed contract v0.6 ... v0.10 tables.
# Original lab file (2026-12-27). Needs only Python 3.10+; g21k is not built or run.
# Registered through the root CMakeLists.txt component list (research/g21k, added by the
# coordinator for contract v0.6).
foreach(_c IN ITEMS kernels corpus reject fields)
  add_test(NAME research.g21k.v6.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v6.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# Contract v0.7 (D-025): Type 12 DO UNTIL LCE kernels, corpus, negatives and field positions.
foreach(_c IN ITEMS kernels corpus reject fields)
  add_test(NAME research.g21k.v7.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v7.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# Contract v0.8 (D-027): ALU/conversion kernels, Type 2/9/11 compute corpus, negatives and fields.
foreach(_c IN ITEMS kernels corpus reject fields)
  add_test(NAME research.g21k.v8.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v8.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# Contract v0.9 (D-029): DAG1 data-addressing kernels, Type 3/4/14/15/17 corpus, negatives and fields.
foreach(_c IN ITEMS kernels corpus reject fields)
  add_test(NAME research.g21k.v9.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v9.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# Contract v0.10 (D-030): shifter kernels, Type 2/6/9/11 shifter corpus, negatives and fields (SHIFTOP).
foreach(_c IN ITEMS kernels corpus reject fields)
  add_test(NAME research.g21k.v10.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v10.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# G4 packaging (D-031): asm21k relocation reference (fixtures/reloc_g4_*.tsv). `fixture` reruns
# g21k only if LAB_G21K_BUILD names a route-2 build (and the local image exists); otherwise it
# checks the tables' internal consistency.
foreach(_c IN ITEMS fixture consistency findings reader)
  add_test(NAME research.g21k.reloc.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_reloc.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# G4p (MODULE-PACKAGING.md s.5/s.6): asm21k tables of the sharc-kc --module outputs
# (fixtures/reloc_kmod_*.tsv over experimental/llvm-sharc/expected/module/*.s).
foreach(_c IN ITEMS fixture consistency findings)
  add_test(NAME research.g21k.kmod.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_reloc.py
                   ${PROJECT_SOURCE_DIR} kmod-${_c})
endforeach()
# Contract v0.11 (D-033): asm21k OBS encodings of the MODE1 stores (fixtures/v11_mode1_*.tsv over
# fixtures/v11/*.s). `fixture` reruns g21k only with LAB_G21K_BUILD set, as research.g21k.reloc.fixture.
foreach(_c IN ITEMS fixture consistency fields findings)
  add_test(NAME research.g21k.v11.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v11.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
# D-040 probe-ext (include/lab/PROBE-EXT.md P1-P5): asm21k OBS encodings (fixtures/probe_ext_*.tsv over
# fixtures/probe_ext/*.s). `fixture` reruns g21k only with LAB_G21K_BUILD set and skips (77) otherwise.
foreach(_c IN ITEMS probes fixture consistency fields findings)
  add_test(NAME research.g21k.probeext.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_probe_ext.py
                   ${PROJECT_SOURCE_DIR} ${_c})
  set_tests_properties(research.g21k.probeext.${_c} PROPERTIES SKIP_RETURN_CODE 77)
endforeach()
# D-045 probe-ext P1 IRQ stores (IMASK, IRPTL, IMASKP): asm21k OBS encodings (fixtures/probe_ext_irq_*.tsv over
# fixtures/probe_ext_irq/*.s). `fixture` reruns g21k only with LAB_G21K_BUILD set and skips (77) otherwise.
foreach(_c IN ITEMS probes fixture consistency fields findings)
  add_test(NAME research.g21k.probeextirq.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_probe_ext_irq.py
                   ${PROJECT_SOURCE_DIR} ${_c})
  set_tests_properties(research.g21k.probeextirq.${_c} PROPERTIES SKIP_RETURN_CODE 77)
endforeach()
# D-051 SZ / NOT SZ (include/lab/DOMAIN_V16.md s.2): asm21k OBS words (fixtures/v16_sz_words.tsv over
# fixtures/v16sz/*.s). `fixture` reruns g21k only with LAB_G21K_BUILD set and skips (77) otherwise;
# `compare` diffs against the lab-asm table ($LAB_V16SZ_TABLE or assembler/V16_SZ_WORDS.tsv), 77 if absent.
foreach(_c IN ITEMS probes fixture fields compare)
  add_test(NAME research.g21k.v16sz.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v16sz.py
                   ${PROJECT_SOURCE_DIR} ${_c})
  set_tests_properties(research.g21k.v16sz.${_c} PROPERTIES SKIP_RETURN_CODE 77)
endforeach()
# D-053 contract v0.17 MODE1 forms (include/lab/DOMAIN_V17.md s.1): asm21k OBS words (fixtures/v17_mode1_words.tsv
# over fixtures/v17mode1/*.s). The tests never run asm21k. `compare` runs lab-asm --contract 17 on every row and
# skips (77) while lab-asm does not accept --contract 17 (or the lab-asm target is not part of this build).
set(_v17_lab_asm "")
if(TARGET lab-asm)
  set(_v17_lab_asm $<TARGET_FILE:lab-asm>)
endif()
foreach(_c IN ITEMS probes fields compare)
  set(_v17_args ${PROJECT_SOURCE_DIR} ${_c})
  if(_c STREQUAL "compare" AND _v17_lab_asm)
    list(APPEND _v17_args ${_v17_lab_asm})
  endif()
  add_test(NAME research.g21k.v17mode1.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v17mode1.py ${_v17_args})
  set_tests_properties(research.g21k.v17mode1.${_c} PROPERTIES SKIP_RETURN_CODE 77)
endforeach()
