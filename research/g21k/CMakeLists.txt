# SHARC Lab g21k research lane: offline checks of the committed contract v0.6 tables.
# Original lab file (2026-12-27). Needs only Python 3.10+; g21k is not built or run.
# Registered when the root CMakeLists.txt adds research/g21k to its component list
# (coordinator-owned; see research/g21k/HANDOFF.md).
foreach(_c IN ITEMS kernels corpus reject fields)
  add_test(NAME research.g21k.v6.${_c}
           COMMAND ${Python3_EXECUTABLE} -B -I ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_v6.py
                   ${PROJECT_SOURCE_DIR} ${_c})
endforeach()
