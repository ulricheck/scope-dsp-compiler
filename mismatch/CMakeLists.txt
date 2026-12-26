# SHARC Lab mismatch lane (MM-001, behavioural track). Pure stdlib Python, offline.
# Python3_EXECUTABLE comes from the root find_package(Python3 3.10 ...). -I ignores
# PYTHON* variables; scripts add reference-models/ and oracle/ to sys.path themselves.
foreach(t IN ITEMS stimulus discriminate reject)
  add_test(NAME mismatch.${t}
           COMMAND ${Python3_EXECUTABLE} -I -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_${t}.py)
  set_tests_properties(mismatch.${t} PROPERTIES
                       ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
                       LABELS "mismatch"
                       TIMEOUT 600)
endforeach()
