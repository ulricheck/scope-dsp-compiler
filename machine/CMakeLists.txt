# Machine lane (G1): logical instruction -> next register state.
# Owned by the machine worker. No downloads, no fast-math, no native CPU flags.
set(LAB_MACHINE_WARNINGS
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror>
  $<$<CXX_COMPILER_ID:MSVC>:/W4 /WX>)

add_library(lab_machine STATIC execute.cpp)
target_link_libraries(lab_machine PUBLIC lab_contract)
target_compile_features(lab_machine PUBLIC cxx_std_20)
set_target_properties(lab_machine PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(lab_machine PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS product alias errors random)
  add_executable(machine_${t}_test tests/${t}.cpp)
  target_link_libraries(machine_${t}_test PRIVATE lab_machine)
  set_target_properties(machine_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()

add_test(NAME machine.product
  COMMAND machine_product_test ${PROJECT_SOURCE_DIR}/fixtures/gain.json)
add_test(NAME machine.alias COMMAND machine_alias_test)
add_test(NAME machine.errors COMMAND machine_errors_test)
add_test(NAME machine.random COMMAND machine_random_test 21065 200000)

# ---- G3: contract v0.2 (lab::v2::execute/step/run) ---------------------------
# execute_v2.cpp references lab::v2::decode as an external symbol (decoder
# lane). It is a separate object so v0.1-only users never need that symbol.
target_sources(lab_machine PRIVATE execute_v2.cpp)

# TEST-ONLY stub decoder (made-up words, not real encodings). Never linked into
# lab_machine; integration links the real lab_decoder instead.
add_library(machine_stub_decoder STATIC tests/stub_decoder.cpp)
target_link_libraries(machine_stub_decoder PUBLIC lab_contract)
set_target_properties(machine_stub_decoder PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS ssfr f32status memory branch kernel atomic random_v2)
  add_executable(machine_v2_${t}_test tests/${t}.cpp)
  # stub after lab_machine so the static link resolves lab::v2::decode from it
  target_link_libraries(machine_v2_${t}_test PRIVATE lab_machine machine_stub_decoder)
  set_target_properties(machine_v2_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v2_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v2_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()

add_test(NAME machine.v2.ssfr COMMAND machine_v2_ssfr_test)
add_test(NAME machine.v2.f32status COMMAND machine_v2_f32status_test)
add_test(NAME machine.v2.memory COMMAND machine_v2_memory_test)
add_test(NAME machine.v2.branch COMMAND machine_v2_branch_test)
add_test(NAME machine.v2.kernel COMMAND machine_v2_kernel_test)
add_test(NAME machine.v2.atomic COMMAND machine_v2_atomic_test 21065 50000)
add_test(NAME machine.v2.random COMMAND machine_v2_random_v2_test 21065 200000)

# ---- G3b: contract v0.3 (lab::v3::execute/step/run) --------------------------
# execute_v3.cpp references lab::v3::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v3.cpp)

# TEST-ONLY v3 stub decoder (table of logical instructions behind made-up words).
add_library(machine_stub_decoder_v3 STATIC tests/stub_decoder_v3.cpp)
target_link_libraries(machine_stub_decoder_v3 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v3 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v3 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS float flags cond memory kernels atomic random v031)
  add_executable(machine_v3_${t}_test tests/${t}_v3.cpp)
  target_link_libraries(machine_v3_${t}_test PRIVATE lab_machine machine_stub_decoder_v3)
  set_target_properties(machine_v3_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v3_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v3_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()

add_test(NAME machine.v3.float COMMAND machine_v3_float_test 21065 100000)
add_test(NAME machine.v3.flags COMMAND machine_v3_flags_test)
add_test(NAME machine.v3.cond COMMAND machine_v3_cond_test)
add_test(NAME machine.v3.memory COMMAND machine_v3_memory_test)
add_test(NAME machine.v3.kernels COMMAND machine_v3_kernels_test 21065 300)
add_test(NAME machine.v3.atomic COMMAND machine_v3_atomic_test 21065 40000)
add_test(NAME machine.v3.random COMMAND machine_v3_random_test 21065 200000)
add_test(NAME machine.v3.v031 COMMAND machine_v3_v031_test)

# ---- G3c: contract v0.4 (lab::v4::execute/step/run, D-022) -------------------
# execute_v4.cpp references lab::v4::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v4.cpp)

# TEST-ONLY v4 stub decoder (table of logical instructions behind made-up words,
# tag 0xD7). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v4 STATIC tests/stub_decoder_v4.cpp)
target_link_libraries(machine_stub_decoder_v4 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v4 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v4 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS jump mf random program atomic v3same)
  add_executable(machine_v4_${t}_test tests/${t}_v4.cpp)
  target_link_libraries(machine_v4_${t}_test PRIVATE lab_machine machine_stub_decoder_v4)
  set_target_properties(machine_v4_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v4_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v4_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# v3same also runs lab::v3::execute, whose object references lab::v3::decode.
target_link_libraries(machine_v4_v3same_test PRIVATE machine_stub_decoder_v3)

add_test(NAME machine.v4.jump COMMAND machine_v4_jump_test)
add_test(NAME machine.v4.mf COMMAND machine_v4_mf_test)
add_test(NAME machine.v4.random COMMAND machine_v4_random_test 21065 200000)
add_test(NAME machine.v4.program COMMAND machine_v4_program_test 21065 20000)
add_test(NAME machine.v4.atomic COMMAND machine_v4_atomic_test 21065 40000)
add_test(NAME machine.v4.v3same COMMAND machine_v4_v3same_test 21065 200000)

# ---- G3d: contract v0.5 (lab::v5::execute/step/run, D-023) -------------------
# execute_v5.cpp references lab::v5::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v5.cpp)

# TEST-ONLY v5 stub decoder (table of logical instructions behind made-up words,
# tag 0xD8). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v5 STATIC tests/stub_decoder_v5.cpp)
target_link_libraries(machine_stub_decoder_v5 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v5 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v5 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS jumppc overlap random program atomic v4same)
  add_executable(machine_v5_${t}_test tests/${t}_v5.cpp)
  target_link_libraries(machine_v5_${t}_test PRIVATE lab_machine machine_stub_decoder_v5)
  set_target_properties(machine_v5_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v5_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v5_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# v4same also runs lab::v4::execute/step, whose object references lab::v4::decode.
target_link_libraries(machine_v5_v4same_test PRIVATE machine_stub_decoder_v4)

add_test(NAME machine.v5.jumppc COMMAND machine_v5_jumppc_test)
add_test(NAME machine.v5.overlap COMMAND machine_v5_overlap_test)
add_test(NAME machine.v5.random COMMAND machine_v5_random_test 21065 200000)
add_test(NAME machine.v5.program COMMAND machine_v5_program_test 21065 20000)
add_test(NAME machine.v5.atomic COMMAND machine_v5_atomic_test 21065 40000)
add_test(NAME machine.v5.v4same COMMAND machine_v5_v4same_test 21065 200000)

# ---- G3e: contract v0.6 (lab::v6::execute/step/run, D-024) -------------------
# execute_v6.cpp references lab::v6::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v6.cpp)

# TEST-ONLY v6 stub decoder (table of logical instructions behind made-up words,
# tag 0xD9). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v6 STATIC tests/stub_decoder_v6.cpp)
target_link_libraries(machine_stub_decoder_v6 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v6 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v6 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS call fields random program atomic v5same)
  add_executable(machine_v6_${t}_test tests/${t}_v6.cpp)
  target_link_libraries(machine_v6_${t}_test PRIVATE lab_machine machine_stub_decoder_v6)
  set_target_properties(machine_v6_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v6_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v6_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# v5same also runs lab::v5::execute/step, whose object references lab::v5::decode.
target_link_libraries(machine_v6_v5same_test PRIVATE machine_stub_decoder_v5)

add_test(NAME machine.v6.call COMMAND machine_v6_call_test)
add_test(NAME machine.v6.fields COMMAND machine_v6_fields_test)
add_test(NAME machine.v6.random COMMAND machine_v6_random_test 21065 200000)
add_test(NAME machine.v6.program COMMAND machine_v6_program_test 21065 20000)
add_test(NAME machine.v6.atomic COMMAND machine_v6_atomic_test 21065 40000)
add_test(NAME machine.v6.v5same COMMAND machine_v6_v5same_test 21065 200000)

# ---- G3f: contract v0.7 (lab::v7::execute/step/run, D-025) -------------------
# execute_v7.cpp references lab::v7::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v7.cpp)

# TEST-ONLY v7 stub decoder (table of logical instructions behind made-up words,
# tag 0xDA). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v7 STATIC tests/stub_decoder_v7.cpp)
target_link_libraries(machine_stub_decoder_v7 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v7 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v7 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS loop fields random program atomic v6same)
  add_executable(machine_v7_${t}_test tests/${t}_v7.cpp)
  target_link_libraries(machine_v7_${t}_test PRIVATE lab_machine machine_stub_decoder_v7)
  set_target_properties(machine_v7_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v7_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v7_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# v6same also runs lab::v6::execute/step, whose object references lab::v6::decode.
target_link_libraries(machine_v7_v6same_test PRIVATE machine_stub_decoder_v6)

add_test(NAME machine.v7.loop COMMAND machine_v7_loop_test)
add_test(NAME machine.v7.fields COMMAND machine_v7_fields_test)
add_test(NAME machine.v7.random COMMAND machine_v7_random_test 21065 200000)
add_test(NAME machine.v7.program COMMAND machine_v7_program_test 21065 20000)
add_test(NAME machine.v7.atomic COMMAND machine_v7_atomic_test 21065 40000)
add_test(NAME machine.v7.v6same COMMAND machine_v7_v6same_test 21065 200000)

# ---- G3g: contract v0.8 (lab::v8::execute/step/run, D-027) -------------------
# execute_v8.cpp references lab::v8::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v8.cpp)

# TEST-ONLY v8 stub decoder (table of logical instructions behind made-up words,
# tag 0xDB). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v8 STATIC tests/stub_decoder_v8.cpp)
target_link_libraries(machine_stub_decoder_v8 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v8 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v8 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS alu cop fields random v7same)
  add_executable(machine_v8_${t}_test tests/${t}_v8.cpp)
  target_link_libraries(machine_v8_${t}_test PRIVATE lab_machine machine_stub_decoder_v8)
  set_target_properties(machine_v8_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v8_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v8_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# random (via ref_v7/ref_v6 delegation) and v7same also run lab::v7 code paths
# whose objects reference lab::v7::decode; ref7 itself is header-only.
target_link_libraries(machine_v8_v7same_test PRIVATE machine_stub_decoder_v7)

add_test(NAME machine.v8.alu COMMAND machine_v8_alu_test)
add_test(NAME machine.v8.cop COMMAND machine_v8_cop_test)
add_test(NAME machine.v8.fields COMMAND machine_v8_fields_test)
add_test(NAME machine.v8.random COMMAND machine_v8_random_test 21065 200000)
add_test(NAME machine.v8.v7same COMMAND machine_v8_v7same_test 21065 200000)

# ---- G3h: contract v0.9 (lab::v9::execute/step/run, D-029) -------------------
# execute_v9.cpp references lab::v9::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v9.cpp)

# TEST-ONLY v9 stub decoder (table of logical instructions behind made-up words,
# tag 0xDC). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v9 STATIC tests/stub_decoder_v9.cpp)
target_link_libraries(machine_stub_decoder_v9 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v9 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v9 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS dag random v8same seq fields)
  add_executable(machine_v9_${t}_test tests/${t}_v9.cpp)
  target_link_libraries(machine_v9_${t}_test PRIVATE lab_machine machine_stub_decoder_v9)
  set_target_properties(machine_v9_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v9_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v9_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# random (through ref_v8) and v8same also run lab::v8 / v7 code paths whose
# objects reference lab::v8::decode / lab::v7::decode.
target_link_libraries(machine_v9_random_test PRIVATE machine_stub_decoder_v8 machine_stub_decoder_v7)
target_link_libraries(machine_v9_v8same_test PRIVATE machine_stub_decoder_v8 machine_stub_decoder_v7)

add_test(NAME machine.v9.dag COMMAND machine_v9_dag_test)
add_test(NAME machine.v9.random COMMAND machine_v9_random_test 21065 200000)
add_test(NAME machine.v9.v8same COMMAND machine_v9_v8same_test 21065 200000)
add_test(NAME machine.v9.seq COMMAND machine_v9_seq_test)
add_test(NAME machine.v9.fields COMMAND machine_v9_fields_test)

# ---- G3i: contract v0.10 (lab::v10::execute/step/run, D-030) -----------------
# execute_v10.cpp references lab::v10::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v10.cpp)

# TEST-ONLY v10 stub decoder (table of logical instructions behind made-up words,
# tag 0xDD). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v10 STATIC tests/stub_decoder_v10.cpp)
target_link_libraries(machine_stub_decoder_v10 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v10 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v10 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS shift random cop v9same fields)
  add_executable(machine_v10_${t}_test tests/${t}_v10.cpp)
  target_link_libraries(machine_v10_${t}_test PRIVATE lab_machine machine_stub_decoder_v10)
  set_target_properties(machine_v10_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v10_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v10_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# random (through ref_v9 / ref_v8) and v9same also run lab::v9 / v8 / v7 code
# paths whose objects reference lab::v9::decode / v8 / v7.
foreach(t IN ITEMS random v9same)
  target_link_libraries(machine_v10_${t}_test PRIVATE machine_stub_decoder_v9 machine_stub_decoder_v8
                        machine_stub_decoder_v7)
endforeach()

add_test(NAME machine.v10.shift COMMAND machine_v10_shift_test)
add_test(NAME machine.v10.random COMMAND machine_v10_random_test 21065 200000)
add_test(NAME machine.v10.cop COMMAND machine_v10_cop_test)
add_test(NAME machine.v10.v9same COMMAND machine_v10_v9same_test 21065 200000)
add_test(NAME machine.v10.fields COMMAND machine_v10_fields_test)

# ---- G3j: contract v0.11 (lab::v11::execute/step/run, D-033) -----------------
# execute_v11.cpp references lab::v11::decode as an external symbol (decoder lane).
target_sources(lab_machine PRIVATE execute_v11.cpp)

# TEST-ONLY v11 stub decoder (table of logical instructions behind made-up words,
# tag 0xDE). Never linked into lab_machine; integration links lab_decoder.
add_library(machine_stub_decoder_v11 STATIC tests/stub_decoder_v11.cpp)
target_link_libraries(machine_stub_decoder_v11 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v11 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v11 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS rnd32 mode1 v10same random)
  add_executable(machine_v11_${t}_test tests/${t}_v11.cpp)
  target_link_libraries(machine_v11_${t}_test PRIVATE lab_machine machine_stub_decoder_v11)
  set_target_properties(machine_v11_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v11_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v11_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
# v10same also runs lab::v10 (and, through gen10 / ref10, v9 / v8 / v7) code
# paths whose objects reference lab::v10::decode / v9 / v8 / v7.
foreach(t IN ITEMS v10same random)
  target_link_libraries(machine_v11_${t}_test PRIVATE machine_stub_decoder_v10 machine_stub_decoder_v9
                        machine_stub_decoder_v8 machine_stub_decoder_v7)
endforeach()

add_test(NAME machine.v11.rnd32 COMMAND machine_v11_rnd32_test)
add_test(NAME machine.v11.mode1 COMMAND machine_v11_mode1_test)
add_test(NAME machine.v11.v10same COMMAND machine_v11_v10same_test 21065 200000)
add_test(NAME machine.v11.random COMMAND machine_v11_random_test 21065 200000)

# machine.v11.v10vec.*: the machine.v10.* sources (hand-derived v0.10 vectors
# and the ref10 random sweep) linked against tests/v10vec_adapter_v11.cpp,
# which defines lab::v10::execute/step/run on top of lab::v11 (MODE1 =
# 0x00010000, x = 0) and checks x = 0 after every call except FLOAT. The
# adapter object comes first, so the archive's execute_v10.o is never pulled in.
foreach(t IN ITEMS shift cop fields random)
  add_executable(machine_v11_v10vec_${t}_test tests/v10vec_adapter_v11.cpp tests/${t}_v10.cpp)
  target_link_libraries(machine_v11_v10vec_${t}_test PRIVATE lab_machine machine_stub_decoder_v10
                        machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
  set_target_properties(machine_v11_v10vec_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v11_v10vec_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v11_v10vec_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v11.v10vec.shift COMMAND machine_v11_v10vec_shift_test)
add_test(NAME machine.v11.v10vec.cop COMMAND machine_v11_v10vec_cop_test)
add_test(NAME machine.v11.v10vec.fields COMMAND machine_v11_v10vec_fields_test)
add_test(NAME machine.v11.v10vec.random COMMAND machine_v11_v10vec_random_test 21065 200000)

# ---- G3k: contract v0.12 (lab::v12::execute/step/run, D-039) -----------------
# execute_v12.cpp references lab::v12::decode = lab::v11::decode (decoder lane,
# re-exported) as an external symbol; the tests use the v11 stub decoder.
target_sources(lab_machine PRIVATE execute_v12.cpp)

foreach(t IN ITEMS lifted unknown brute)
  add_executable(machine_v12_${t}_test tests/${t}_v12.cpp)
  target_link_libraries(machine_v12_${t}_test PRIVATE lab_machine machine_stub_decoder_v11)
  set_target_properties(machine_v12_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v12_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v12_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v12.lifted COMMAND machine_v12_lifted_test)
add_test(NAME machine.v12.unknown COMMAND machine_v12_unknown_test)
add_test(NAME machine.v12.brute COMMAND machine_v12_brute_test 21065 300000)

# machine.v12.v11same: seeded v0.11 equivalence (DOMAIN_V12 §5) against the
# real lab::v11; gen10 (and through it v9..v7) objects need their stub decoders.
add_executable(machine_v12_v11same_test tests/v11same_v12.cpp)
target_link_libraries(machine_v12_v11same_test PRIVATE lab_machine machine_stub_decoder_v11 machine_stub_decoder_v10
                      machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
set_target_properties(machine_v12_v11same_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v12_v11same_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v12_v11same_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v12.v11same COMMAND machine_v12_v11same_test 21065 250000)

# machine.v12.v11vec.*: every existing v0.11 test source (and, chained through
# tests/v10vec_adapter_v11.cpp, the machine.v10.* vector sources) linked against
# tests/v11vec_adapter_v12.cpp, which defines lab::v11::execute/step/run as a
# side-by-side run of lab::v12 and the frozen v0.11 code (execute_v11.cpp
# compiled again as lab::v11ref, tests/v11ref_v12.cpp) with the DOMAIN_V12 §5
# check on every call. The adapter object comes first, so the archive's
# execute_v11.o is never pulled in.
add_library(machine_v11ref_v12 OBJECT tests/v11ref_v12.cpp)
target_link_libraries(machine_v11ref_v12 PUBLIC lab_contract)
target_compile_definitions(machine_v11ref_v12 PRIVATE v11=v11ref)
set_target_properties(machine_v11ref_v12 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v11ref_v12 PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v11ref_v12 PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)

foreach(t IN ITEMS rnd32 mode1 random v10same)
  add_executable(machine_v12_v11vec_${t}_test tests/v11vec_adapter_v12.cpp tests/${t}_v11.cpp
                 $<TARGET_OBJECTS:machine_v11ref_v12>)
  target_link_libraries(machine_v12_v11vec_${t}_test PRIVATE lab_machine machine_stub_decoder_v11
                        machine_stub_decoder_v10 machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
  set_target_properties(machine_v12_v11vec_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v12_v11vec_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v12_v11vec_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v12.v11vec.rnd32 COMMAND machine_v12_v11vec_rnd32_test)
add_test(NAME machine.v12.v11vec.mode1 COMMAND machine_v12_v11vec_mode1_test)
add_test(NAME machine.v12.v11vec.random COMMAND machine_v12_v11vec_random_test 21065 200000)
add_test(NAME machine.v12.v11vec.v10same COMMAND machine_v12_v11vec_v10same_test 21065 200000)

foreach(t IN ITEMS shift cop fields random)
  add_executable(machine_v12_v10vec_${t}_test tests/v10vec_adapter_v11.cpp tests/v11vec_adapter_v12.cpp
                 tests/${t}_v10.cpp $<TARGET_OBJECTS:machine_v11ref_v12>)
  target_link_libraries(machine_v12_v10vec_${t}_test PRIVATE lab_machine machine_stub_decoder_v10
                        machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
  set_target_properties(machine_v12_v10vec_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v12_v10vec_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v12_v10vec_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v12.v10vec.shift COMMAND machine_v12_v10vec_shift_test)
add_test(NAME machine.v12.v10vec.cop COMMAND machine_v12_v10vec_cop_test)
add_test(NAME machine.v12.v10vec.fields COMMAND machine_v12_v10vec_fields_test)
add_test(NAME machine.v12.v10vec.random COMMAND machine_v12_v10vec_random_test 21065 200000)

# ---- G3l: contract v0.13 (lab::v13::execute/step/run, D-042) -----------------
# execute_v13.cpp references lab::v13::decode (decoder lane) as an external
# symbol; the tests use a TEST-ONLY v13 stub decoder (made-up words).
target_sources(lab_machine PRIVATE execute_v13.cpp)

add_library(machine_stub_decoder_v13 STATIC tests/stub_decoder_v13.cpp)
target_link_libraries(machine_stub_decoder_v13 PUBLIC lab_contract)
set_target_properties(machine_stub_decoder_v13 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v13 PRIVATE ${LAB_MACHINE_WARNINGS})

foreach(t IN ITEMS flags forms until brute)
  add_executable(machine_v13_${t}_test tests/${t}_v13.cpp)
  target_link_libraries(machine_v13_${t}_test PRIVATE lab_machine machine_stub_decoder_v13)
  set_target_properties(machine_v13_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v13_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v13_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v13.flags COMMAND machine_v13_flags_test)
add_test(NAME machine.v13.forms COMMAND machine_v13_forms_test)
add_test(NAME machine.v13.until COMMAND machine_v13_until_test)
add_test(NAME machine.v13.brute COMMAND machine_v13_brute_test 21065 300000)

# machine.v13.v12same: seeded v0.12 equivalence (DOMAIN_V13 §6) against the
# real lab::v12 (gen10 and through it v9..v7 objects need their stub decoders).
add_executable(machine_v13_v12same_test tests/v12same_v13.cpp)
target_link_libraries(machine_v13_v12same_test PRIVATE lab_machine machine_stub_decoder_v13 machine_stub_decoder_v11
                      machine_stub_decoder_v10 machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
set_target_properties(machine_v13_v12same_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v13_v12same_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v13_v12same_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v13.v12same COMMAND machine_v13_v12same_test 21065 250000)

# ---- G3m: contract v0.14 (lab::v14::execute/step/run, D-044) -----------------
# execute_v14.cpp is execute_v13.cpp in namespace lab::v14 with the DOMAIN_V14
# §1 flag rules G1-G3. lab::v14::decode is lab::v13::decode, so the tests use
# the TEST-ONLY v13 stub decoder (made-up words).
target_sources(lab_machine PRIVATE execute_v14.cpp)

add_executable(machine_v14_flags_test tests/flags_v14.cpp)
target_link_libraries(machine_v14_flags_test PRIVATE lab_machine machine_stub_decoder_v13)
set_target_properties(machine_v14_flags_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v14_flags_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v14_flags_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v14.flags COMMAND machine_v14_flags_test)

# machine.v14.refine: seeded DOMAIN_V14 §5 refinement of the real lab::v13
# (the v12same generators need the gen10 objects and their stub decoders).
add_executable(machine_v14_refine_test tests/refine_v14.cpp)
target_link_libraries(machine_v14_refine_test PRIVATE lab_machine machine_stub_decoder_v13 machine_stub_decoder_v11
                      machine_stub_decoder_v10 machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
set_target_properties(machine_v14_refine_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v14_refine_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v14_refine_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v14.refine COMMAND machine_v14_refine_test 21065 300000)

# ---- G3n: contract v0.15 (lab::v15::execute/step/run, D-046) -----------------
# execute_v15.cpp is execute_v14.cpp in namespace lab::v15 with the DOMAIN_V15
# §1 case H1 (a written overflowing product -> +-Inf). lab::v15::decode is
# lab::v13::decode, so the tests use the TEST-ONLY v13 stub decoder.
target_sources(lab_machine PRIVATE execute_v15.cpp)

add_executable(machine_v15_h1_test tests/h1_v15.cpp)
target_link_libraries(machine_v15_h1_test PRIVATE lab_machine machine_stub_decoder_v13)
set_target_properties(machine_v15_h1_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v15_h1_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v15_h1_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v15.h1 COMMAND machine_v15_h1_test)

# machine.v15.extend: seeded DOMAIN_V15 §5 extension of the real lab::v14.
add_executable(machine_v15_extend_test tests/extend_v15.cpp)
target_link_libraries(machine_v15_extend_test PRIVATE lab_machine machine_stub_decoder_v13 machine_stub_decoder_v11
                      machine_stub_decoder_v10 machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
set_target_properties(machine_v15_extend_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v15_extend_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v15_extend_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v15.extend COMMAND machine_v15_extend_test 21065 300000)

# ---- G3o: contract v0.16 (lab::v16::execute/step/run, D-051) -----------------
# execute_v16.cpp is execute_v15.cpp in namespace lab::v16 (v0.16 types) with
# DOMAIN_V16 S1 (SSFR ties to even, region c), C1 (IF SZ / NOT SZ) and F1 (sz
# known only after BTST). step() decodes through the DECODE SWITCH in
# execute_v16.cpp: 1 (current) = lab::v16::decode (decoder lane; integration
# links lab_decoder); 0 = lab::v13::decode mapped to the v0.16 types. The tests
# link the TEST-ONLY v16 stub (tests/stub_decoder_v16.cpp) and v13 stub, so
# they build and pass in both switch positions.
target_sources(lab_machine PRIVATE execute_v16.cpp)

add_library(machine_stub_decoder_v16 STATIC tests/stub_decoder_v16.cpp)
target_link_libraries(machine_stub_decoder_v16 PUBLIC lab_contract machine_stub_decoder_v13)
set_target_properties(machine_stub_decoder_v16 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v16 PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_stub_decoder_v16 PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)

foreach(t IN ITEMS ssfr sz)
  add_executable(machine_v16_${t}_test tests/${t}_v16.cpp)
  target_link_libraries(machine_v16_${t}_test PRIVATE lab_machine machine_stub_decoder_v16 machine_stub_decoder_v13)
  set_target_properties(machine_v16_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v16_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v16_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v16.ssfr COMMAND machine_v16_ssfr_test 21065 1000000)
add_test(NAME machine.v16.sz COMMAND machine_v16_sz_test 21065)

# machine.v16.refine: seeded v16-vs-v15 refinement (the v15.extend generators
# need the gen10 objects and their stub decoders).
add_executable(machine_v16_refine_test tests/refine_v16.cpp)
target_link_libraries(machine_v16_refine_test PRIVATE lab_machine machine_stub_decoder_v16 machine_stub_decoder_v13
                      machine_stub_decoder_v11 machine_stub_decoder_v10 machine_stub_decoder_v9
                      machine_stub_decoder_v8 machine_stub_decoder_v7)
set_target_properties(machine_v16_refine_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v16_refine_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v16_refine_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v16.refine COMMAND machine_v16_refine_test 21065 300000)

# machine.v16.switched: execute_v16.cpp compiled into the test with the DECODE
# SWITCH at 1 (step() calls lab::v16::decode = the TEST-ONLY v16 stub here), so
# the sz-reading step()/run() paths are tested before the decoder lane merges.
# Standalone: it does not link lab_machine.
add_executable(machine_v16_switched_test tests/switched_v16.cpp execute_v16.cpp)
target_link_libraries(machine_v16_switched_test PRIVATE lab_contract machine_stub_decoder_v16 machine_stub_decoder_v13)
target_compile_definitions(machine_v16_switched_test PRIVATE LAB_MACHINE_V16_DECODE=1)
target_compile_features(machine_v16_switched_test PRIVATE cxx_std_20)
set_target_properties(machine_v16_switched_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v16_switched_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v16_switched_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v16.switched COMMAND machine_v16_switched_test 21065 20000)

# ---- G3p: contract v0.17 (lab::v17::execute/step/run, D-053) -----------------
# execute_v17.cpp is execute_v16.cpp in namespace lab::v17 (v0.17 types) with
# DOMAIN_V17 §1 (MODE1 = DM(addr), BIT SET / CLR MODE1), §2 (only RND32 may
# change) and §3 (mode1_settling: the next instruction must be settling-safe).
# step() decodes through the DECODE SWITCH in execute_v17.cpp: 1 (current) =
# lab::v17::decode (decoder lane, an external symbol until it merges; only
# lab::v17::step / run users need it); 0 = lab::v16::decode mapped to the v0.17
# types. The tests link the TEST-ONLY v17 stub (tests/stub_decoder_v17.cpp: tag
# 0xE0 words, every other word through the v16 stub), so they build and pass in
# both switch positions.
target_sources(lab_machine PRIVATE execute_v17.cpp)

add_library(machine_stub_decoder_v17 STATIC tests/stub_decoder_v17.cpp)
target_link_libraries(machine_stub_decoder_v17 PUBLIC lab_contract machine_stub_decoder_v16)
set_target_properties(machine_stub_decoder_v17 PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_stub_decoder_v17 PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_stub_decoder_v17 PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)

foreach(t IN ITEMS mode1 settle refuse)
  add_executable(machine_v17_${t}_test tests/${t}_v17.cpp)
  target_link_libraries(machine_v17_${t}_test PRIVATE lab_machine machine_stub_decoder_v17 machine_stub_decoder_v16
                        machine_stub_decoder_v13)
  set_target_properties(machine_v17_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(machine_v17_${t}_test PRIVATE ${LAB_MACHINE_WARNINGS})
  target_include_directories(machine_v17_${t}_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
endforeach()
add_test(NAME machine.v17.mode1 COMMAND machine_v17_mode1_test 21065 200000)
add_test(NAME machine.v17.settle COMMAND machine_v17_settle_test)
add_test(NAME machine.v17.refuse COMMAND machine_v17_refuse_test)

# machine.v17.switched: execute_v17.cpp compiled into the test with the DECODE
# SWITCH at 1 (step() calls lab::v17::decode = the TEST-ONLY v17 stub): the
# save / set / settle / body / restore / settle kernel and the refusals through
# step() and run(). Standalone: it does not link lab_machine; expected values are
# literal (the execute_v16.cpp static_asserts and NOTES_V11 derivations).
add_executable(machine_v17_switched_test tests/switched_v17.cpp execute_v17.cpp)
target_link_libraries(machine_v17_switched_test PRIVATE lab_contract machine_stub_decoder_v17
                      machine_stub_decoder_v16 machine_stub_decoder_v13)
target_compile_definitions(machine_v17_switched_test PRIVATE LAB_MACHINE_V17_DECODE=1)
target_compile_features(machine_v17_switched_test PRIVATE cxx_std_20)
set_target_properties(machine_v17_switched_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v17_switched_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v17_switched_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v17.switched COMMAND machine_v17_switched_test)

# machine.v17.switch0: execute_v17.cpp with the DECODE SWITCH at 0 (lab::v16::decode
# mapped): v16 words step as before, a v0.17-only stub word is not decodable.
add_executable(machine_v17_switch0_test tests/switch0_v17.cpp execute_v17.cpp)
target_link_libraries(machine_v17_switch0_test PRIVATE lab_contract machine_stub_decoder_v17
                      machine_stub_decoder_v16 machine_stub_decoder_v13)
target_compile_definitions(machine_v17_switch0_test PRIVATE LAB_MACHINE_V17_DECODE=0)
target_compile_features(machine_v17_switch0_test PRIVATE cxx_std_20)
set_target_properties(machine_v17_switch0_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v17_switch0_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v17_switch0_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v17.switch0 COMMAND machine_v17_switch0_test)

# machine.v17.v16_equiv: seeded v17-vs-v16 equivalence on v0.16 instructions and
# programs (the machine.v16.refine generators, copied; they need the gen10
# objects and their stub decoders).
add_executable(machine_v17_v16_equiv_test tests/v16equiv_v17.cpp)
target_link_libraries(machine_v17_v16_equiv_test PRIVATE lab_machine machine_stub_decoder_v17
                      machine_stub_decoder_v16 machine_stub_decoder_v13 machine_stub_decoder_v11
                      machine_stub_decoder_v10 machine_stub_decoder_v9 machine_stub_decoder_v8 machine_stub_decoder_v7)
set_target_properties(machine_v17_v16_equiv_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(machine_v17_v16_equiv_test PRIVATE ${LAB_MACHINE_WARNINGS})
target_include_directories(machine_v17_v16_equiv_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tests)
add_test(NAME machine.v17.v16_equiv COMMAND machine_v17_v16_equiv_test 21065 300000)
