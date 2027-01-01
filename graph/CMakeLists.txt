# SHARC Lab graph lane (study v0, graph/HANDOFF.md). Offline only: no device, daemon or network access.
# Included from the root with add_subdirectory(graph) after `assembler` and `module` (it needs the lab-asm
# target). Python stdlib only; uses module/writer and module/cycles read-only.
if(TARGET lab-asm)
  set(_graph_py ${Python3_EXECUTABLE} -I -B)
  add_test(NAME graph.overhead.table
           COMMAND ${_graph_py} ${CMAKE_CURRENT_SOURCE_DIR}/tools/overhead.py
                   --root ${PROJECT_SOURCE_DIR} --lab-asm $<TARGET_FILE:lab-asm>
                   --work ${CMAKE_CURRENT_BINARY_DIR}/t_overhead_table
                   table --check ${CMAKE_CURRENT_SOURCE_DIR}/OVERHEAD.md)
  add_test(NAME graph.overhead.sum
           COMMAND ${_graph_py} ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_overhead.py
                   --root ${PROJECT_SOURCE_DIR} --lab-asm $<TARGET_FILE:lab-asm>
                   --work ${CMAKE_CURRENT_BINARY_DIR}/t_overhead_sum)
  add_test(NAME graph.fusion.sketch
           COMMAND ${_graph_py} ${CMAKE_CURRENT_SOURCE_DIR}/tools/fusion_sketch.py
                   --root ${PROJECT_SOURCE_DIR} --lab-asm $<TARGET_FILE:lab-asm>
                   --work ${CMAKE_CURRENT_BINARY_DIR}/t_fusion_sketch
                   --check ${CMAKE_CURRENT_SOURCE_DIR}/FUSION-V0.md)
  set_tests_properties(graph.overhead.table graph.overhead.sum graph.fusion.sketch PROPERTIES TIMEOUT 300)
endif()
