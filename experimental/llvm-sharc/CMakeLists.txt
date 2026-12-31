# SHARC Lab A8 (lab/llvm): experimental restricted LLVM IR -> SHARC translator.
# Guarded: without the pinned LLVM 18.1 package the whole directory is skipped
# so other lanes keep building (D-016). No downloads, no fast-math.
find_package(LLVM 18.1 CONFIG QUIET HINTS /usr/lib/llvm-18/lib/cmake/llvm)
if(NOT LLVM_FOUND)
  message(STATUS "llvm-sharc: LLVM 18.1 not found; experimental/llvm-sharc skipped")
  return()
endif()
if(NOT LLVM_PACKAGE_VERSION VERSION_EQUAL 18.1.3)
  message(STATUS "llvm-sharc: found LLVM ${LLVM_PACKAGE_VERSION}; pinned version is 18.1.3 (D-016), results may differ")
endif()
message(STATUS "llvm-sharc: using LLVM ${LLVM_PACKAGE_VERSION} from ${LLVM_DIR}")

set(LLVM_SHARC_WARNINGS
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra -Wpedantic -Wshadow -Werror>)
# Host float must be strict binary32: no contraction, no fast-math.
set(LLVM_SHARC_FP $<$<CXX_COMPILER_ID:GNU,Clang>:-ffp-contract=off -fno-fast-math>)

llvm_map_components_to_libnames(LLVM_SHARC_LIBS core analysis irreader asmparser support)

add_library(llvm_sharc_core STATIC src/abi.cpp src/subset.cpp src/switch.cpp src/interp.cpp src/codegen.cpp src/mexec.cpp src/v8num.cpp)
target_include_directories(llvm_sharc_core PUBLIC src)
target_include_directories(llvm_sharc_core SYSTEM PUBLIC ${LLVM_INCLUDE_DIRS})
target_compile_definitions(llvm_sharc_core PUBLIC ${LLVM_DEFINITIONS})
target_compile_features(llvm_sharc_core PUBLIC cxx_std_20)
target_compile_options(llvm_sharc_core PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_link_libraries(llvm_sharc_core PUBLIC ${LLVM_SHARC_LIBS})
if(NOT LLVM_ENABLE_RTTI)
  target_compile_options(llvm_sharc_core PUBLIC $<$<CXX_COMPILER_ID:GNU,Clang>:-fno-rtti>)
endif()

add_executable(sharc-kc src/main.cpp)
target_link_libraries(sharc-kc PRIVATE llvm_sharc_core)
target_compile_options(sharc-kc PRIVATE ${LLVM_SHARC_WARNINGS})

set(LS_DIR ${CMAKE_CURRENT_SOURCE_DIR})
set(LS_KERNELS gain_f32 attenuverter mixer2 muladd onepole phase_acc phase_u32 gain_q31)

# (b) emitted assembly and logical listings against committed expected text.
foreach(k IN LISTS LS_KERNELS)
  add_test(NAME llvm_sharc.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k})
endforeach()
# Contract v0.4-v0.7 kernels (conditional/PC-relative jumps, multifunction,
# CALL/RTS, DO UNTIL LCE) and option variants: assembly and v0.7 listing.
set(LS_KERNELS_V7 clip_knee biquad ms_width pow_n smooth8 decay_nest shaper2 comp_knee clip_knee_abs)
foreach(k IN LISTS LS_KERNELS_V7)
  add_test(NAME llvm_sharc.v7.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v7)
endforeach()
# Contract v0.8 kernels (fixed-point ALU and logic, carry chain, float
# ABS/NEG/MIN/MAX, FIX/TRUNC/FLOAT): assembly and v0.8 listing.
set(LS_KERNELS_V8 q31_pan iclamp phase64 rect_limit quant)
foreach(k IN LISTS LS_KERNELS_V8)
  add_test(NAME llvm_sharc.v8.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v8)
endforeach()
# Contract v0.9 kernels (DAG1 addressing: linear array streams, circular
# buffers): assembly and v0.9 listing (IR-SUBSET-V9.md).
set(LS_KERNELS_V9 delayv fir8 comb blockgain)
foreach(k IN LISTS LS_KERNELS_V9)
  add_test(NAME llvm_sharc.v9.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v9)
endforeach()
# Contract v0.10 kernels (the shifter, D-030): assembly and v0.10 listing
# (IR-SUBSET-V10.md).
set(LS_KERNELS_V10 xorshift bitcrush field12 flagrot)
foreach(k IN LISTS LS_KERNELS_V10)
  add_test(NAME llvm_sharc.v10.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v10)
endforeach()
# IR-SUBSET-V11.md kernels (compares as values, i1 logic, i32/i1 phis,
# nsw/nuw, unsigned compares, umin/umax; no new contract forms): assembly
# and the v0.10-format listing.
set(LS_KERNELS_V11 gate_hyst gate_hyst_f gate_edge clock_div)
foreach(k IN LISTS LS_KERNELS_V11)
  add_test(NAME llvm_sharc.v11.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v11)
endforeach()
# IR-SUBSET-V12.md kernels (loads through a chosen slot pointer, constant
# stores, mul by a constant; no new contract forms): assembly and the
# v0.10-format listing.
set(LS_KERNELS_V12 chooser step_seq mul_const)
foreach(k IN LISTS LS_KERNELS_V12)
  add_test(NAME llvm_sharc.v12.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v12)
endforeach()
# IR-SUBSET-V13.md kernels (register spilling; no new contract forms):
# assembly and the v0.10-format listing.
set(LS_KERNELS_V13 shift16 arp8 chord4 stress13)
foreach(k IN LISTS LS_KERNELS_V13)
  add_test(NAME llvm_sharc.v13.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_asm.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k} --v13)
endforeach()
# IR-SUBSET-V13.md: kernels that fit the register file compile byte-identically
# with or without a spill area, and report no spill code.
add_test(NAME llvm_sharc.v13.nospill
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_nospill.py $<TARGET_FILE:sharc-kc> ${LS_DIR})
# IR-SUBSET-V13.md §4: the --module texts (spill words after the slot layout,
# expected/module_v13/<k>.s) and their cost (flow model syncCycles,
# expected/module_v13/cycles.tsv).
foreach(k IN LISTS LS_KERNELS_V13)
  add_test(NAME llvm_sharc.v13.module.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_module.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k})
endforeach()
if(TARGET lab-asm AND EXISTS ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py)
  add_test(NAME llvm_sharc.v13.cycles
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_cycles13.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm>
            ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py ${LS_DIR})
else()
  message(STATUS "llvm-sharc: lab-asm or module/cycles/flow_model.py not present; llvm_sharc.v13.cycles not built")
endif()
# Golden comparisons ignore only the LLVM version token of the sharc-kc header
# line (a newer 18.1.x point release must pass; any other change must fail).
add_test(NAME llvm_sharc.golden.version_neutral
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_version_neutral.py $<TARGET_FILE:sharc-kc> ${LS_DIR})
add_test(NAME llvm_sharc.golden.version_neutral.negative
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_version_neutral.py $<TARGET_FILE:sharc-kc> ${LS_DIR} --negative)
add_executable(llvm_sharc_version_neutral_test tests/version_neutral.cpp)
target_link_libraries(llvm_sharc_version_neutral_test PRIVATE llvm_sharc_core)
target_compile_options(llvm_sharc_version_neutral_test PRIVATE ${LLVM_SHARC_WARNINGS})
add_test(NAME llvm_sharc.golden.version_neutral.cxx COMMAND llvm_sharc_version_neutral_test ${LS_DIR})
# Rejections: every negative case must fail with exit 2 and its diagnostic.
add_test(NAME llvm_sharc.reject
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_reject.py $<TARGET_FILE:sharc-kc> ${LS_DIR})
add_test(NAME llvm_sharc.abi
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_abi.py $<TARGET_FILE:sharc-kc> ${LS_DIR})

# (a) golden: native C (GCC, strict) == IR interpreter == lane-local executor.
# The kernel C sources are also valid C++; they are compiled natively here by
# the lab compiler (GCC 13) with strict FP as an independent host reference.
add_library(llvm_sharc_hostkernels STATIC tests/host_kernels.cpp)
target_include_directories(llvm_sharc_hostkernels PRIVATE kernels src)
target_compile_options(llvm_sharc_hostkernels PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels PRIVATE cxx_std_20)
add_executable(llvm_sharc_golden_test tests/golden.cpp)
target_link_libraries(llvm_sharc_golden_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels)
target_compile_options(llvm_sharc_golden_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_golden_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.golden COMMAND llvm_sharc_golden_test 21065 4096)

# Reference-model comparison (VCV semantics, reference-models/vcvref).
add_test(NAME llvm_sharc.refmodel
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_refmodel.py $<TARGET_FILE:sharc-kc> ${LS_DIR}
          ${PROJECT_SOURCE_DIR}/reference-models)

# (c) lab emulator integration through contract v0.2 (machine lane library,
# lane-local stub decode of table-index words; no machine/decoder edits).
if(TARGET lab_machine)
  add_executable(llvm_sharc_emulator_test tests/emulator.cpp tests/stub_decode.cpp)
  target_link_libraries(llvm_sharc_emulator_test PRIVATE llvm_sharc_core lab_machine lab_contract)
  target_compile_options(llvm_sharc_emulator_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
  target_compile_definitions(llvm_sharc_emulator_test PRIVATE LS_DIR="${LS_DIR}")
  add_test(NAME llvm_sharc.emulator COMMAND llvm_sharc_emulator_test 21065 2048)
else()
  message(STATUS "llvm-sharc: lab_machine not present; llvm_sharc.emulator not built")
endif()
# (d) contract v0.4-v0.7: asm21k words (self-generated fixture) decoded by the
# real lab::v7 decoder and run on the real lab::v7 machine (lanes' libraries).
if(TARGET lab_machine AND TARGET lab_decoder)
  add_executable(llvm_sharc_v7_emulator_test tests/emulator7.cpp)
  target_link_libraries(llvm_sharc_v7_emulator_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels lab_machine lab_decoder lab_contract)
  target_compile_options(llvm_sharc_v7_emulator_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
  target_compile_definitions(llvm_sharc_v7_emulator_test PRIVATE LS_DIR="${LS_DIR}")
  add_test(NAME llvm_sharc.v7.emulator COMMAND llvm_sharc_v7_emulator_test 21065 1024)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder not present; llvm_sharc.v7.emulator not built")
endif()
# (e) contract v0.8: the v0.8 kernels' asm21k words (expected/asm21k_words_v8.tsv)
# decoded by the real lab::v8 decoder and run on the real lab::v8 machine.
if(TARGET lab_machine AND TARGET lab_decoder)
  add_executable(llvm_sharc_v8_emulator_test tests/emulator8.cpp)
  target_link_libraries(llvm_sharc_v8_emulator_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels lab_machine lab_decoder lab_contract)
  target_compile_options(llvm_sharc_v8_emulator_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
  target_compile_definitions(llvm_sharc_v8_emulator_test PRIVATE LS_DIR="${LS_DIR}")
  add_test(NAME llvm_sharc.v8.emulator COMMAND llvm_sharc_v8_emulator_test 21065 2048)
endif()
# (f) contract v0.9: golden (IR interpreter == native C == lane-local
# executor) and, with the lanes' libraries, the asm21k words of the v0.9
# kernels (expected/asm21k_words_v9.tsv) == lab-asm words, decoded by the real
# lab::v9 decoder and run on the real lab::v9 machine.
add_library(llvm_sharc_hostkernels9 STATIC tests/host_kernels9.cpp)
target_include_directories(llvm_sharc_hostkernels9 PRIVATE kernels)
target_link_libraries(llvm_sharc_hostkernels9 PRIVATE llvm_sharc_core)
target_compile_options(llvm_sharc_hostkernels9 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels9 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v9_test tests/v9.cpp)
target_link_libraries(llvm_sharc_v9_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels9)
target_compile_options(llvm_sharc_v9_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v9_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v9.golden COMMAND llvm_sharc_v9_test golden 21065 512)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v9_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v9_test PRIVATE LS_V9_EMULATOR=1)
  add_test(NAME llvm_sharc.v9.emulator COMMAND llvm_sharc_v9_test emulator 21065 1024)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v9.emulator not built")
endif()
# (g) contract v0.10 (the shifter): golden (IR interpreter == native C ==
# lane-local executor) and, with the lanes' libraries, the asm21k words of the
# v0.10 kernels (expected/asm21k_words_v10.tsv) == lab-asm words, decoded by the
# real lab::v10 decoder and run on the real lab::v10 machine.
add_library(llvm_sharc_hostkernels10 STATIC tests/host_kernels10.cpp)
target_include_directories(llvm_sharc_hostkernels10 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels10 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels10 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v10_test tests/v10.cpp)
target_link_libraries(llvm_sharc_v10_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels10)
target_compile_options(llvm_sharc_v10_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v10_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v10.golden COMMAND llvm_sharc_v10_test golden 21065 1024)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v10_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v10_test PRIVATE LS_V10_EMULATOR=1)
  add_test(NAME llvm_sharc.v10.emulator COMMAND llvm_sharc_v10_test emulator 21065 1024)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v10.emulator not built")
endif()
# (g2) IR-SUBSET-V11.md: golden (IR interpreter == native C == lane-local
# executor, plus hand-written IR cases and the exhaustive sign-bias check)
# and, with the lanes' libraries, the asm21k words of the V11 kernels
# (expected/asm21k_words_v11.tsv) == lab-asm words, decoded by the real
# lab::v10 decoder and run on the real lab::v10 machine.
add_library(llvm_sharc_hostkernels11 STATIC tests/host_kernels11.cpp)
target_include_directories(llvm_sharc_hostkernels11 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels11 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels11 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v11_test tests/v11.cpp)
target_link_libraries(llvm_sharc_v11_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels11)
target_compile_options(llvm_sharc_v11_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v11_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v11.golden COMMAND llvm_sharc_v11_test golden 21065 512)
add_test(NAME llvm_sharc.v11.bias COMMAND llvm_sharc_v11_test bias 0 0)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v11_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v11_test PRIVATE LS_V11_EMULATOR=1)
  add_test(NAME llvm_sharc.v11.emulator COMMAND llvm_sharc_v11_test emulator 21065 512)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v11.emulator not built")
endif()
# (g3) IR-SUBSET-V12.md: golden (IR interpreter == native C == lane-local
# executor, plus hand-written IR cases), the mul-by-constant check (digit
# strings of 2M+ constants, compiled code of about 200 constants on dense and
# random words) and, with the lanes' libraries, the asm21k words of the V12
# kernels (expected/asm21k_words_v12.tsv) == lab-asm words, decoded by the real
# lab::v10 decoder and run on the real lab::v10 machine.
add_library(llvm_sharc_hostkernels12 STATIC tests/host_kernels12.cpp)
target_include_directories(llvm_sharc_hostkernels12 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels12 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels12 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v12_test tests/v12.cpp)
target_link_libraries(llvm_sharc_v12_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels12)
target_compile_options(llvm_sharc_v12_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v12_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v12.golden COMMAND llvm_sharc_v12_test golden 21065 512)
add_test(NAME llvm_sharc.v12.mul COMMAND llvm_sharc_v12_test mul 21065 1024)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v12_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v12_test PRIVATE LS_V12_EMULATOR=1)
  add_test(NAME llvm_sharc.v12.emulator COMMAND llvm_sharc_v12_test emulator 21065 512)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v12.emulator not built")
endif()
# (g4) IR-SUBSET-V13.md (register spilling): golden (IR interpreter == native C
# == lane-local executor, hand-written IR cases, spill diagnostics), squeeze
# (every earlier kernel at max_regs 12..3), random (seeded high-pressure IR
# programs) and, with the lanes' libraries, the asm21k words of the V13 kernels
# (expected/asm21k_words_v13.tsv) == lab-asm words on the real lab::v10 decoder
# and machine, and the --module texts (expected/module_v13/) run on lab::v10.
add_library(llvm_sharc_hostkernels13 STATIC tests/host_kernels13.cpp)
target_include_directories(llvm_sharc_hostkernels13 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels13 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels13 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v13_test tests/v13.cpp)
target_link_libraries(llvm_sharc_v13_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels13)
target_compile_options(llvm_sharc_v13_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v13_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v13.golden COMMAND llvm_sharc_v13_test golden 21065 512)
add_test(NAME llvm_sharc.v13.squeeze COMMAND llvm_sharc_v13_test squeeze 21065 48)
# The allocator property test: 4 x 40 seeded programs (seeds 21065..21068).
foreach(sd 21065 21066 21067 21068)
  add_test(NAME llvm_sharc.v13.random.${sd} COMMAND llvm_sharc_v13_test random ${sd} 40)
endforeach()
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v13_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v13_test PRIVATE LS_V13_EMULATOR=1)
  add_test(NAME llvm_sharc.v13.emulator COMMAND llvm_sharc_v13_test emulator 21065 256)
  add_test(NAME llvm_sharc.v13.module COMMAND llvm_sharc_v13_test module 21065 128)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v13.emulator/module not built")
endif()
# Cross-lane: compiled gain_q31 listing == decoded words of integration/kernels/gain.tsv.
if(TARGET lab_decoder AND EXISTS ${PROJECT_SOURCE_DIR}/integration/kernels/gain.tsv)
  add_executable(llvm_sharc_g3_listing_test tests/g3_listing.cpp)
  target_link_libraries(llvm_sharc_g3_listing_test PRIVATE llvm_sharc_core lab_decoder lab_contract)
  target_compile_options(llvm_sharc_g3_listing_test PRIVATE ${LLVM_SHARC_WARNINGS})
  target_compile_definitions(llvm_sharc_g3_listing_test PRIVATE LS_DIR="${LS_DIR}")
  add_test(NAME llvm_sharc.g3_listing
    COMMAND llvm_sharc_g3_listing_test ${PROJECT_SOURCE_DIR}/integration/kernels/gain.tsv)
endif()

# Graph compilation experiment (llvm-link/opt of the pinned toolchain).
find_program(LS_LLVM_LINK llvm-link HINTS ${LLVM_TOOLS_BINARY_DIR} NO_DEFAULT_PATH)
find_program(LS_OPT opt HINTS ${LLVM_TOOLS_BINARY_DIR} NO_DEFAULT_PATH)
if(LS_LLVM_LINK AND LS_OPT)
  add_test(NAME llvm_sharc.graph
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/graph.py --check $<TARGET_FILE:sharc-kc> ${LS_DIR}
            ${LS_LLVM_LINK} ${LS_OPT} ${CMAKE_CURRENT_BINARY_DIR}/graph-work)
else()
  message(STATUS "llvm-sharc: llvm-link/opt not found; llvm_sharc.graph not registered")
endif()
add_test(NAME llvm_sharc.partition
  COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/partition.py --self-test)
set_tests_properties(llvm_sharc.refmodel llvm_sharc.partition PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
# (h) sharc-kc --module (include/lab/MODULE-PACKAGING.md section 2, D-031):
# symbolic module text per kernel (structural rules incl. G4-A4 param routing,
# expected/module/<k>.s or <k>.refused), and the relocated images on the real lab::v10 machine.
set(LS_KERNELS_MODULE gain_f32 attenuverter mixer2 muladd onepole phase_acc phase_u32 gain_q31
    clip_knee clip_knee_abs biquad ms_width pow_n smooth8 decay_nest shaper2 comp_knee
    q31_pan iclamp phase64 rect_limit quant delayv fir8 comb blockgain xorshift bitcrush field12 flagrot
    gate_hyst gate_hyst_f gate_edge clock_div chooser step_seq mul_const)
foreach(k IN LISTS LS_KERNELS_MODULE)
  add_test(NAME llvm_sharc.module.asm.${k}
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_module.py $<TARGET_FILE:sharc-kc> ${LS_DIR} ${k})
endforeach()
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  add_executable(llvm_sharc_module_test tests/module.cpp)
  target_include_directories(llvm_sharc_module_test PRIVATE tests)
  target_link_libraries(llvm_sharc_module_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels llvm_sharc_hostkernels9 llvm_sharc_hostkernels10
                        llvm_sharc_hostkernels11 llvm_sharc_hostkernels12 lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_options(llvm_sharc_module_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
  target_compile_definitions(llvm_sharc_module_test PRIVATE LS_DIR="${LS_DIR}")
  add_test(NAME llvm_sharc.module.emulator COMMAND llvm_sharc_module_test 21065 512)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.module.emulator not built")
endif()
# (g5) IR-SUBSET-V14.md (contract v0.16: single-bit tests as BTST + IF SZ /
# IF NOT SZ, sharc-kc --contract 16): the goldens (expected/v14/), the cost
# against the default lowering over every kernel (expected/v14/cycles.tsv),
# golden (IR interpreter == native C == lane-local executor, hand-written IR
# cases), negative (the SZ rule; with the lanes' libraries the real lab::v16
# machine, decoder and lab-asm), and with the lanes' libraries the asm21k
# words (expected/asm21k_words_v14.tsv) == lab-asm --contract 16 words on the
# real lab::v16 decoder and machine, and the --module texts on lab::v16.
set(LS_KERNELS_V14 bitgate trigmask bitrev clkdiv2n step_seq)
if(TARGET lab-asm)
  foreach(k IN LISTS LS_KERNELS_V14)
    add_test(NAME llvm_sharc.v14.asm.${k}
      COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_v14.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm> ${LS_DIR} ${k})
  endforeach()
  if(EXISTS ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py)
    add_test(NAME llvm_sharc.v14.cycles
      COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_cycles14.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm>
              ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py ${LS_DIR})
  endif()
else()
  message(STATUS "llvm-sharc: lab-asm not present; llvm_sharc.v14.asm/cycles not built")
endif()
add_library(llvm_sharc_hostkernels14 STATIC tests/host_kernels14.cpp)
target_include_directories(llvm_sharc_hostkernels14 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels14 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels14 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v14_test tests/v14.cpp)
target_link_libraries(llvm_sharc_v14_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels14 llvm_sharc_hostkernels12)
target_compile_options(llvm_sharc_v14_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v14_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v14.golden COMMAND llvm_sharc_v14_test golden 21065 256)
add_test(NAME llvm_sharc.v14.negative COMMAND llvm_sharc_v14_test negative 0 0)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v14_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v14_test PRIVATE LS_V14_EMULATOR=1)
  add_test(NAME llvm_sharc.v14.emulator COMMAND llvm_sharc_v14_test emulator 21065 256)
  add_test(NAME llvm_sharc.v14.module COMMAND llvm_sharc_v14_test module 21065 128)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v14.emulator/module not built")
endif()
# (g6) IR-SUBSET-V15.md (`switch` as compare chains or balanced compare trees,
# switch lookup tables and constant arrays rewritten into switches, local
# arrays in the .abi `local` area with DM(Mm, Ia) for data-dependent indices):
# the goldens (expected/v15/), the cost of each switch lowering
# (expected/v15/cycles.tsv), golden (IR interpreter == native C == lane-local
# executor, every switch lowering, hand-written IR cases), negative (every
# V15 rejection and the .abi `local` checks), and with the lanes' libraries
# the asm21k words (expected/asm21k_words_v15.tsv) == lab-asm words on the
# real lab::v16 decoder and machine, and the --module texts on lab::v16.
set(LS_KERNELS_V15 modesel drumsw chordtab median5 wavelut)
if(TARGET lab-asm)
  foreach(k IN LISTS LS_KERNELS_V15)
    add_test(NAME llvm_sharc.v15.asm.${k}
      COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_v15.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm> ${LS_DIR} ${k})
  endforeach()
  if(EXISTS ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py)
    add_test(NAME llvm_sharc.v15.cycles
      COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_cycles15.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm>
              ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py ${LS_DIR})
  endif()
else()
  message(STATUS "llvm-sharc: lab-asm not present; llvm_sharc.v15.asm/cycles not built")
endif()
add_library(llvm_sharc_hostkernels15 STATIC tests/host_kernels15.cpp)
target_include_directories(llvm_sharc_hostkernels15 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels15 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels15 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v15_test tests/v15.cpp)
target_link_libraries(llvm_sharc_v15_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels15)
target_compile_options(llvm_sharc_v15_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v15_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v15.golden COMMAND llvm_sharc_v15_test golden 21065 256)
add_test(NAME llvm_sharc.v15.negative COMMAND llvm_sharc_v15_test negative 0 0)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v15_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v15_test PRIVATE LS_V15_EMULATOR=1)
  add_test(NAME llvm_sharc.v15.emulator COMMAND llvm_sharc_v15_test emulator 21065 128)
  add_test(NAME llvm_sharc.v15.module COMMAND llvm_sharc_v15_test module 21065 64)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v15.emulator/module not built")
endif()
# (g7) IR-SUBSET-V16.md (contract v0.17: per-module RND32, sharc-kc
# --contract 17 with a `mode1save` .abi line): the goldens (expected/v16/),
# the cost of the MODE1 sequence over every float kernel
# (expected/v16/cycles.tsv), golden (every kernel at contract 16 and 17: text
# unchanged without RND32-dependent ops; IR interpreter == native C ==
# lane-local executor under MODE1 0x14FC), negative (injected faults are
# internal errors, mutated code breaks the MODE1 rule, the .abi checks), and
# with the lanes' libraries the real lab::v17 decoder and machine under the
# Pulsar II MODE1 (asm21k words of expected/v16/asm21k_words.tsv == lab-asm
# --contract 17 words) and the --module texts on lab::v17.
set(LS_KERNELS_V16 gain_f32 biquad clip_knee shaper2 decay_nest fir8 stress13 modesel drumsw q31_pan)
if(TARGET lab-asm)
  foreach(k IN LISTS LS_KERNELS_V16)
    add_test(NAME llvm_sharc.v16.asm.${k}
      COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_v16.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm> ${LS_DIR} ${k})
  endforeach()
  if(EXISTS ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py)
    add_test(NAME llvm_sharc.v16.cycles
      COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_cycles16.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm>
              ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py ${LS_DIR})
  endif()
else()
  message(STATUS "llvm-sharc: lab-asm not present; llvm_sharc.v16.asm/cycles not built")
endif()
add_executable(llvm_sharc_v16_test tests/v16.cpp)
target_link_libraries(llvm_sharc_v16_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels llvm_sharc_hostkernels9
                      llvm_sharc_hostkernels10 llvm_sharc_hostkernels11 llvm_sharc_hostkernels12 llvm_sharc_hostkernels13
                      llvm_sharc_hostkernels14 llvm_sharc_hostkernels15)
target_compile_options(llvm_sharc_v16_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v16_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v16.golden COMMAND llvm_sharc_v16_test golden 21065 48)
add_test(NAME llvm_sharc.v16.negative COMMAND llvm_sharc_v16_test negative 0 0)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v16_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v16_test PRIVATE LS_V16_EMULATOR=1)
  add_test(NAME llvm_sharc.v16.emulator COMMAND llvm_sharc_v16_test emulator 21065 48)
  add_test(NAME llvm_sharc.v16.module COMMAND llvm_sharc_v16_test module 21065 32)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v16.emulator/module not built")
endif()
# (g8) IR-SUBSET-V17.md (async_in, phase 1): the kernels of async/ (MIDI-clock
# divider, async float control). golden (IR interpreter == native C ==
# lane-local executor, one Type 14 load per async_in, goldens
# expected/v17/), negative, and with the lanes' libraries the real lab::v17
# decoder and machine (mid-sample writes of the async word, asm21k words of
# expected/v17/asm21k_words.tsv == lab-asm --contract 17 words) and the
# --module texts on lab::v17 (with the `param` contrast of HYP-A1).
add_library(llvm_sharc_hostkernels17 STATIC tests/host_kernels17.cpp)
target_include_directories(llvm_sharc_hostkernels17 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels17 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels17 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v17_test tests/v17.cpp)
target_link_libraries(llvm_sharc_v17_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels17)
target_compile_options(llvm_sharc_v17_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v17_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v17.golden COMMAND llvm_sharc_v17_test golden 21065 64)
add_test(NAME llvm_sharc.v17.negative COMMAND llvm_sharc_v17_test negative 0 0)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v17_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v17_test PRIVATE LS_V17_EMULATOR=1)
  add_test(NAME llvm_sharc.v17.emulator COMMAND llvm_sharc_v17_test emulator 21065 24)
  add_test(NAME llvm_sharc.v17.module COMMAND llvm_sharc_v17_test module 21065 32)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v17.emulator/module not built")
endif()
# (g9) IR-SUBSET-V18.md (`table[i]` with a proven run-time index): the kernels
# of tables/ (the VCV example table[place & 15], an 8-step sequencer, a chord
# table). golden (IR interpreter == native C == lane-local executor; every
# accepted proof form as an IR case), negative (every unproven bound), and
# with the lanes' libraries the real lab::v17 decoder and machine (asm21k
# words of expected/v18/asm21k_words.tsv == lab-asm words) and the --module
# texts; the cost against a switch lookup (expected/v18/cycles.tsv).
add_library(llvm_sharc_hostkernels18 STATIC tests/host_kernels18.cpp)
target_include_directories(llvm_sharc_hostkernels18 PRIVATE kernels)
target_compile_options(llvm_sharc_hostkernels18 PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_features(llvm_sharc_hostkernels18 PRIVATE cxx_std_20)
add_executable(llvm_sharc_v18_test tests/v18.cpp)
target_link_libraries(llvm_sharc_v18_test PRIVATE llvm_sharc_core llvm_sharc_hostkernels18)
target_compile_options(llvm_sharc_v18_test PRIVATE ${LLVM_SHARC_WARNINGS} ${LLVM_SHARC_FP})
target_compile_definitions(llvm_sharc_v18_test PRIVATE LS_DIR="${LS_DIR}")
add_test(NAME llvm_sharc.v18.golden COMMAND llvm_sharc_v18_test golden 21065 64)
add_test(NAME llvm_sharc.v18.negative COMMAND llvm_sharc_v18_test negative 0 0)
if(TARGET lab_machine AND TARGET lab_decoder AND TARGET lab_assembler)
  target_link_libraries(llvm_sharc_v18_test PRIVATE lab_machine lab_decoder lab_assembler lab_contract)
  target_compile_definitions(llvm_sharc_v18_test PRIVATE LS_V18_EMULATOR=1)
  add_test(NAME llvm_sharc.v18.emulator COMMAND llvm_sharc_v18_test emulator 21065 32)
  add_test(NAME llvm_sharc.v18.module COMMAND llvm_sharc_v18_test module 21065 32)
else()
  message(STATUS "llvm-sharc: lab_machine/lab_decoder/lab_assembler not present; llvm_sharc.v18.emulator/module not built")
endif()
if(TARGET lab-asm AND EXISTS ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py)
  add_test(NAME llvm_sharc.v18.cycles
    COMMAND ${Python3_EXECUTABLE} -I -B ${LS_DIR}/tools/check_cycles18.py $<TARGET_FILE:sharc-kc> $<TARGET_FILE:lab-asm>
            ${PROJECT_SOURCE_DIR}/module/cycles/flow_model.py ${LS_DIR})
endif()
