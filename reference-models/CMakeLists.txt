# SHARC Lab A7: independent VCV reference models (stdlib-only Python, offline).
# Python3_EXECUTABLE is provided by the root find_package(Python3 3.10 ...).
set(REFMODEL_TESTS common attenuverter vca mixer slew sample_hold adsr lfo binary32)
foreach(name IN LISTS REFMODEL_TESTS)
  add_test(NAME refmodel.${name}
           COMMAND ${Python3_EXECUTABLE} -I -B ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_${name}.py)
  set_tests_properties(refmodel.${name} PROPERTIES
                       ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
                       LABELS "refmodel"
                       TIMEOUT 60)
endforeach()
