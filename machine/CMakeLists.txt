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
