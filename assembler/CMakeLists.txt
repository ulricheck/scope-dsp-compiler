# SHARC Lab assembler lane (D-028): lab encoder (lab::v10::Instruction -> 48-bit word) and the
# lab-asm text assembler. Owned by lab/assembler. C++20, no new dependencies, no downloads.
# Independent of the decoder lane: no decoder sources, tables or libraries are used.
set(LAB_ASM_WARNINGS
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror>
  $<$<CXX_COMPILER_ID:MSVC>:/W4 /WX>)

add_library(lab_assembler STATIC src/encode.cpp src/assemble.cpp src/probe_ext.cpp)
target_include_directories(lab_assembler PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(lab_assembler PUBLIC lab_contract)
target_compile_features(lab_assembler PUBLIC cxx_std_20)
set_target_properties(lab_assembler PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(lab_assembler PRIVATE ${LAB_ASM_WARNINGS})

add_executable(lab-asm src/main.cpp)
target_link_libraries(lab-asm PRIVATE lab_assembler)
set_target_properties(lab-asm PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(lab-asm PRIVATE ${LAB_ASM_WARNINGS})

foreach(t IN ITEMS unit roundtrip)
  add_executable(assembler_${t}_test tests/${t}.cpp)
  target_link_libraries(assembler_${t}_test PRIVATE lab_assembler)
  set_target_properties(assembler_${t}_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(assembler_${t}_test PRIVATE ${LAB_ASM_WARNINGS})
endforeach()

add_test(NAME assembler.unit COMMAND assembler_unit_test)
add_test(NAME assembler.roundtrip COMMAND assembler_roundtrip_test 21065 200000)
foreach(_c IN ITEMS corpus reject kernels)
  add_test(NAME assembler.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()

# lab.obj.v1 (D-031, include/lab/MODULE-PACKAGING.md s.3): forms (golden objects), rejections, and
# the seeded link invariant (object + relocations == --format words --extern).
foreach(_c IN ITEMS forms reject property)
  add_test(NAME assembler.obj.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/obj.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()

# Contract v0.11 (D-033, DOMAIN_V11 s.1): the MODE1 stores. encode/text: TR-derived words, rejections
# and seeded properties; fixtures/obj: lab-asm in every output format against the asm21k R-register
# store rows and lab.obj.v1 type 3 relocations.
add_executable(assembler_v11_test tests/v11.cpp)
target_link_libraries(assembler_v11_test PRIVATE lab_assembler)
set_target_properties(assembler_v11_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(assembler_v11_test PRIVATE ${LAB_ASM_WARNINGS})
foreach(_c IN ITEMS encode text)
  add_test(NAME assembler.v11.${_c} COMMAND assembler_v11_test ${_c} 1133 20000)
endforeach()
foreach(_c IN ITEMS fixtures obj)
  add_test(NAME assembler.v11.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/v11.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()
# Round trip through lab::v11::decode: built only when the decoder lane's v0.11 source is in the tree
# and listed in decoder/CMakeLists.txt; otherwise the test reports SKIP (77).
set(_lab_asm_v11_decode FALSE)
if(TARGET lab_decoder)
  file(GLOB _lab_asm_dec_srcs "${PROJECT_SOURCE_DIR}/decoder/src/*.cpp")
  file(READ "${PROJECT_SOURCE_DIR}/decoder/CMakeLists.txt" _lab_asm_dec_cmake)
  foreach(_f IN LISTS _lab_asm_dec_srcs)
    file(STRINGS "${_f}" _hit REGEX "namespace lab::v11")
    get_filename_component(_n "${_f}" NAME)
    string(FIND "${_lab_asm_dec_cmake}" "${_n}" _listed)
    if(_hit AND NOT _listed EQUAL -1)
      set(_lab_asm_v11_decode TRUE)
    endif()
  endforeach()
endif()
if(_lab_asm_v11_decode)
  add_executable(assembler_v11_decode_test tests/v11.cpp)
  target_link_libraries(assembler_v11_decode_test PRIVATE lab_assembler lab_decoder)
  target_compile_definitions(assembler_v11_decode_test PRIVATE LAB_ASM_V11_DECODE)
  set_target_properties(assembler_v11_decode_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(assembler_v11_decode_test PRIVATE ${LAB_ASM_WARNINGS})
  add_test(NAME assembler.v11.decode COMMAND assembler_v11_decode_test decode 1133 20000)
else()
  add_test(NAME assembler.v11.decode COMMAND assembler_v11_test decode)
endif()
set_tests_properties(assembler.v11.decode PROPERTIES SKIP_RETURN_CODE 77)
# lab::v13::decode (= lab::v14::decode), detected the same way: the probe decode test then also checks
# that every P1 word (D-045 included) stays outside contract v0.13/v0.14.
set(_lab_asm_v13_decode FALSE)
if(_lab_asm_v11_decode)
  foreach(_f IN LISTS _lab_asm_dec_srcs)
    file(STRINGS "${_f}" _hit REGEX "namespace lab::v13")
    get_filename_component(_n "${_f}" NAME)
    string(FIND "${_lab_asm_dec_cmake}" "${_n}" _listed)
    if(_hit AND NOT _listed EQUAL -1)
      set(_lab_asm_v13_decode TRUE)
    endif()
  endforeach()
endif()

# Probe-only extension (include/lab/PROBE-EXT.md, D-040): lab-asm --probe-ext forms P1-P5. encode/text:
# TR-derived words for every form x register x condition x S, rejections with and without the option,
# seeded properties; decode: every probe word is still rejected by lab::v11::decode, every P1 word (D-045
# included) by lab::v13::decode when built (SKIP without the decoder); cli: lab-asm in every output format against tests/probe_ext_expected.tsv, lab.obj.v1
# relocations, rejections; normal: every repository source assembles identically with and without the
# option.
add_executable(assembler_probeext_test tests/probe_ext.cpp)
target_link_libraries(assembler_probeext_test PRIVATE lab_assembler)
set_target_properties(assembler_probeext_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(assembler_probeext_test PRIVATE ${LAB_ASM_WARNINGS})
foreach(_c IN ITEMS encode text)
  add_test(NAME assembler.probeext.${_c} COMMAND assembler_probeext_test ${_c} 4040 5000)
endforeach()
if(_lab_asm_v11_decode)
  add_executable(assembler_probeext_decode_test tests/probe_ext.cpp)
  target_link_libraries(assembler_probeext_decode_test PRIVATE lab_assembler lab_decoder)
  target_compile_definitions(assembler_probeext_decode_test PRIVATE LAB_ASM_V11_DECODE)
  if(_lab_asm_v13_decode)
    target_compile_definitions(assembler_probeext_decode_test PRIVATE LAB_ASM_V13_DECODE)
  endif()
  set_target_properties(assembler_probeext_decode_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(assembler_probeext_decode_test PRIVATE ${LAB_ASM_WARNINGS})
  add_test(NAME assembler.probeext.decode COMMAND assembler_probeext_decode_test decode 4040 5000)
else()
  add_test(NAME assembler.probeext.decode COMMAND assembler_probeext_test decode)
endif()
set_tests_properties(assembler.probeext.decode PROPERTIES SKIP_RETURN_CODE 77)
foreach(_c IN ITEMS fixture obj reject normal)
  add_test(NAME assembler.probeext.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/probe_ext.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()

# Contract v0.13 (D-042, DOMAIN_V13 s.2): PROBE-EXT P2-P5 as ordinary forms (B1-B4), lab::v13::Instruction encoder.
# encode/text: TR-derived words, encode(v13) = encode_probe = the v0.11 TRUE form with COND, the v0.13 rejections,
# seeded properties; fixture/cli: lab-asm without --probe-ext against tests/probe_ext_expected.tsv and the g21k
# probe_ext corpus (research/g21k/fixtures/probe_ext_*.tsv), and --encode with the v0.13 names.
add_executable(assembler_v13_test tests/v13.cpp)
target_link_libraries(assembler_v13_test PRIVATE lab_assembler)
set_target_properties(assembler_v13_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(assembler_v13_test PRIVATE ${LAB_ASM_WARNINGS})
foreach(_c IN ITEMS encode text)
  add_test(NAME assembler.v13.${_c} COMMAND assembler_v13_test ${_c} 1313 20000)
endforeach()
foreach(_c IN ITEMS fixture corpus cli)
  add_test(NAME assembler.v13.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/v13.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()
set_tests_properties(assembler.v13.corpus PROPERTIES SKIP_RETURN_CODE 77)

# Contract v0.16 (D-051, DOMAIN_V16 s.2): the conditions SZ (COND 8) and NOT SZ (COND 24) with Options::contract = 16
# (lab-asm --contract 16). words: V16_SZ_WORDS.tsv against TR field builds, lab-asm and encode(lab::v16); roundtrip:
# every row against its IF EQ..GT twins (structure equal except COND) and seeded encode(v16) vs encode(v13);
# refuse: SZ refused without 16 (unchanged diagnostic), DO UNTIL SZ refused at 16; decode: the EQ twins through
# lab::v13::decode (SKIP without the decoder); cli/normal: lab-asm formats, --encode, and every repository source
# unchanged by --contract 13..16.
add_executable(assembler_v16_test tests/v16.cpp)
target_link_libraries(assembler_v16_test PRIVATE lab_assembler)
set_target_properties(assembler_v16_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(assembler_v16_test PRIVATE ${LAB_ASM_WARNINGS})
foreach(_c IN ITEMS words refuse)
  add_test(NAME assembler.v16.${_c} COMMAND assembler_v16_test ${_c} ${CMAKE_CURRENT_SOURCE_DIR}/V16_SZ_WORDS.tsv)
endforeach()
add_test(NAME assembler.v16.roundtrip
         COMMAND assembler_v16_test roundtrip ${CMAKE_CURRENT_SOURCE_DIR}/V16_SZ_WORDS.tsv 1616 40000)
if(_lab_asm_v13_decode)
  add_executable(assembler_v16_decode_test tests/v16.cpp)
  target_link_libraries(assembler_v16_decode_test PRIVATE lab_assembler lab_decoder)
  target_compile_definitions(assembler_v16_decode_test PRIVATE LAB_ASM_V13_DECODE)
  set_target_properties(assembler_v16_decode_test PROPERTIES CXX_EXTENSIONS OFF)
  target_compile_options(assembler_v16_decode_test PRIVATE ${LAB_ASM_WARNINGS})
  add_test(NAME assembler.v16.decode COMMAND assembler_v16_decode_test decode ${CMAKE_CURRENT_SOURCE_DIR}/V16_SZ_WORDS.tsv)
else()
  add_test(NAME assembler.v16.decode COMMAND assembler_v16_test decode ${CMAKE_CURRENT_SOURCE_DIR}/V16_SZ_WORDS.tsv)
endif()
set_tests_properties(assembler.v16.decode PROPERTIES SKIP_RETURN_CODE 77)
foreach(_c IN ITEMS cli normal)
  add_test(NAME assembler.v16.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/v16.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()

# Contract v0.17 (D-053, DOMAIN_V17 s.1-2): MODE1 = DM(<addr32>), BIT SET / CLR MODE1 with Options::contract = 17
# (lab-asm --contract 17). words: V17_MODE1_WORDS.tsv against TR field builds, lab-asm and encode(lab::v17); refuse:
# unchanged pre-v0.17 diagnostics below 17, DOMAIN_V17 s.2 masks, TGL/TST/XOR, other SREGs and MODE1 loads, delay
# slots and DO loop ends, encoder field errors; roundtrip: seeded text -> word -> TR fields -> encode, 16 == 17 for
# v0.16 statements, seeded encode(v17) == encode(v16); cli/normal: lab-asm formats, lab.obj.v1, --encode, the asm21k
# BIT rows, and every repository source unchanged by --contract 16 and 17.
add_executable(assembler_v17_test tests/v17.cpp)
target_link_libraries(assembler_v17_test PRIVATE lab_assembler)
set_target_properties(assembler_v17_test PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(assembler_v17_test PRIVATE ${LAB_ASM_WARNINGS})
foreach(_c IN ITEMS words refuse)
  add_test(NAME assembler.v17.${_c} COMMAND assembler_v17_test ${_c} ${CMAKE_CURRENT_SOURCE_DIR}/V17_MODE1_WORDS.tsv)
endforeach()
add_test(NAME assembler.v17.roundtrip
         COMMAND assembler_v17_test roundtrip ${CMAKE_CURRENT_SOURCE_DIR}/V17_MODE1_WORDS.tsv 1717 40000)
foreach(_c IN ITEMS cli normal)
  add_test(NAME assembler.v17.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/v17.py
                   ${PROJECT_SOURCE_DIR} $<TARGET_FILE:lab-asm> ${_c})
endforeach()
