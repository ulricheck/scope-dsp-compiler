# Oracle lane: pure Python tests run with the root interpreter. No C++ targets,
# no imports from decoder/ or machine/.
foreach(t IN ITEMS exact repeat capture)
  add_test(NAME oracle.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_${t}.py)
  set_tests_properties(oracle.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# G3 (contract v0.2): SSFR 1.31 / gain-kernel vectors, rejected rows, f32 status.
foreach(t IN ITEMS exact repeat rejected)
  add_test(NAME oracle.v2.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v2_${t}.py)
  set_tests_properties(oracle.v2.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.3 (D-019): float/int ops and the 11 V3 kernels.
foreach(t IN ITEMS exact repeat kernels)
  add_test(NAME oracle.v3.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v3_${t}.py)
  set_tests_properties(oracle.v3.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.4 (D-022): float multifunction ops and the 8 V4 kernels.
foreach(t IN ITEMS exact kernels repeat mutation)
  add_test(NAME oracle.v4.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v4_${t}.py)
  set_tests_properties(oracle.v4.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.5 (D-023): overlap (MUL/ALU same destination) ops and the 3 V5 kernels.
foreach(t IN ITEMS ops kernels repeat mutation)
  add_test(NAME oracle.v5.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v5_${t}.py)
  set_tests_properties(oracle.v5.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.6 (D-024): calls, returns, PC stack, Type 9/11 branch with compute, 4 V6 kernels.
foreach(t IN ITEMS ops kernels repeat mutation)
  add_test(NAME oracle.v6.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v6_${t}.py)
  set_tests_properties(oracle.v6.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.7 (D-025): counter-based DO UNTIL LCE loops, loop stack, 4 V7 kernels.
foreach(t IN ITEMS ops kernels repeat mutation)
  add_test(NAME oracle.v7.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v7_${t}.py)
  set_tests_properties(oracle.v7.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.8 (D-027): conversions, fixed-point ALU and logic, float ABS/NEG/MIN/MAX, 4 V8 kernels.
foreach(t IN ITEMS ops kernels repeat mutation)
  add_test(NAME oracle.v8.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v8_${t}.py)
  set_tests_properties(oracle.v8.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# A8 (LLVM sharc-kc) kernels: C-semantics rows lab.a8kernels.v1 for the 14 v0.4-v0.8 kernels.
foreach(t IN ITEMS rows second mutation)
  add_test(NAME oracle.a8.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_a8_${t}.py)
  set_tests_properties(oracle.a8.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 300)
endforeach()

# Contract v0.9 (D-029): DAG1 data addressing and circular buffers, 3 V9 kernels (oracle/V9-SCHEMA.md).
foreach(t IN ITEMS ops kernels repeat second mutation)
  add_test(NAME oracle.v9.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v9_${t}.py)
  set_tests_properties(oracle.v9.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.10 (D-030): shifter ops (_r and _i forms), 3 V10 kernels (oracle/V10-SCHEMA.md).
foreach(t IN ITEMS ops kernels repeat second mutation)
  add_test(NAME oracle.v10.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v10_${t}.py)
  set_tests_properties(oracle.v10.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# A8 (LLVM sharc-kc) contract v0.9 kernels: rows lab.a8v9.v1 for delayv, fir8, comb, blockgain (oracle/A8V9-SCHEMA.md).
foreach(t IN ITEMS rows repeat second mutation)
  add_test(NAME oracle.a8v9.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_a8v9_${t}.py)
  set_tests_properties(oracle.a8v9.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# A8 (LLVM sharc-kc) contract v0.10 kernels: rows lab.a8v10.v1 for xorshift, bitcrush, field12, flagrot (oracle/A8V10-SCHEMA.md).
foreach(t IN ITEMS rows repeat second mutation)
  add_test(NAME oracle.a8v10.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_a8v10_${t}.py)
  set_tests_properties(oracle.a8v10.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.11 (D-033): MODE1 state, 40-bit register file, RND32, MODE1 stores (oracle/V11-SCHEMA.md).
foreach(t IN ITEMS ops repeat second mutation)
  add_test(NAME oracle.v11.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v11_${t}.py)
  set_tests_properties(oracle.v11.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# A8 kernels under contract v0.11 MODE1 (lab.a8v11.v1) and the studio T2 predictions (oracle/A8V11-SCHEMA.md).
foreach(t IN ITEMS rows studio repeat second mutation)
  add_test(NAME oracle.a8v11.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_a8v11_${t}.py)
  set_tests_properties(oracle.a8v11.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.12 (D-039): lifted domains L1-L10, unknown flags (lab.v12ops.v1, oracle/ORACLE.md "Contract v0.12").
foreach(t IN ITEMS exact repeat coverage v11 studio)
  add_test(NAME oracle.v12.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v12_${t}.py)
  set_tests_properties(oracle.v12.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.13 (D-042): flag rules F1-F11, MODIFY, conditional moves, IF cond JUMP with a compute, DO UNTIL
# (lab.v13ops.v1, oracle/ORACLE.md "Contract v0.13").
foreach(t IN ITEMS exact second repeat coverage equivalence studio)
  add_test(NAME oracle.v13.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v13_${t}.py)
  set_tests_properties(oracle.v13.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.14 (D-044): G1-G3 flags (or_ashift_r / ashift_i / or_ashift_i sv as F1, the discarded overflowing
# product of either sign) (lab.v14ops.v1, oracle/ORACLE.md "Contract v0.14").
foreach(t IN ITEMS exact repeat coverage diff)
  add_test(NAME oracle.v14.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v14_${t}.py)
  set_tests_properties(oracle.v14.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.15 (D-046): H1, the written overflowing product under RND32 = 0 gives +-Inf (mn = sign, mv = 1,
# mvs = 1) (lab.v15ops.v1, oracle/ORACLE.md "Contract v0.15").
foreach(t IN ITEMS exact repeat coverage diff)
  add_test(NAME oracle.v15.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v15_${t}.py)
  set_tests_properties(oracle.v15.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.16 (D-051): SSFR ties to even and region c, the SZ / NOT SZ conditions, sz known only after BTST
# (lab.v16ops.v1 with the encoder's words, oracle/ORACLE.md "Contract v0.16").
foreach(t IN ITEMS exact repeat coverage diff words)
  add_test(NAME oracle.v16.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v16_${t}.py)
  set_tests_properties(oracle.v16.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()

# Contract v0.17 (D-053): per-module RND32, the MODE1 load and BIT SET / CLR MODE1, the settling rule
# (lab.v17ops.v1 with the encoder's words, oracle/ORACLE.md "Contract v0.17").
foreach(t IN ITEMS exact repeat coverage diff words)
  add_test(NAME oracle.v17.${t}
           COMMAND ${Python3_EXECUTABLE} -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_v17_${t}.py)
  set_tests_properties(oracle.v17.${t} PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1" TIMEOUT 600)
endforeach()
