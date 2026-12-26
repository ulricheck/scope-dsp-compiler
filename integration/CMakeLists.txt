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
