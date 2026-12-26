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
