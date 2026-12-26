# SHARC Lab A5: read-only module inspector (Python stdlib only, no build step).
set(_mi_cases
  fixtures_reproducible
  cli_json
  coff_plain
  coff_truncated
  coff_badcounts
  scrambled_not_decoded
  entropy
  word_alignment
  chunks
  limits
  readonly_and_refusals
  fuzz)
foreach(_c IN LISTS _mi_cases)
  add_test(NAME module_inspector.${_c}
           COMMAND ${Python3_EXECUTABLE} -I ${CMAKE_CURRENT_SOURCE_DIR}/test_modinspect.py ${_c})
  set_tests_properties(module_inspector.${_c} PROPERTIES TIMEOUT 120)
endforeach()
