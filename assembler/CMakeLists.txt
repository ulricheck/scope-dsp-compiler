# SHARC Lab assembler lane (D-028): lab encoder (lab::v10::Instruction -> 48-bit word) and the
# lab-asm text assembler. Owned by lab/assembler. C++20, no new dependencies, no downloads.
# Independent of the decoder lane: no decoder sources, tables or libraries are used.
set(LAB_ASM_WARNINGS
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror>
  $<$<CXX_COMPILER_ID:MSVC>:/W4 /WX>)

add_library(lab_assembler STATIC src/encode.cpp src/assemble.cpp)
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
