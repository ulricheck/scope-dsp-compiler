# SHARC Lab module lane (G4 offline preparation, D-017). Owned by lab/module.
# Offline only: no device, PCI, /dev, daemon or network access in any test.
set(LAB_MODULE_WARNINGS -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Wshadow -Werror)

add_library(lab_module_encoder STATIC src/encoder.cpp)
target_include_directories(lab_module_encoder PUBLIC include)
target_link_libraries(lab_module_encoder PUBLIC lab_contract)
target_compile_options(lab_module_encoder PRIVATE ${LAB_MODULE_WARNINGS})

add_executable(lab_module_encode src/encode_cli.cpp)
target_link_libraries(lab_module_encode PRIVATE lab_module_encoder)
target_compile_options(lab_module_encode PRIVATE ${LAB_MODULE_WARNINGS})

set(_mod_py ${Python3_EXECUTABLE} -I)
set(_mod_dir ${CMAKE_CURRENT_SOURCE_DIR})
set(_mod_out ${CMAKE_CURRENT_BINARY_DIR})

# ---- encoder ---------------------------------------------------------------
add_executable(module_encoder_test tests/encoder_test.cpp)
target_compile_options(module_encoder_test PRIVATE ${LAB_MODULE_WARNINGS})
target_link_libraries(module_encoder_test PRIVATE lab_module_encoder)
add_test(NAME module.encoder.external
         COMMAND module_encoder_test external ${PROJECT_SOURCE_DIR}/integration/kernels/gain.tsv
                 ${PROJECT_SOURCE_DIR}/integration/review_cases.tsv)
add_test(NAME module.encoder.golden COMMAND module_encoder_test golden)
add_test(NAME module.encoder.negative COMMAND module_encoder_test negative)
if(TARGET lab_decoder)
  target_link_libraries(module_encoder_test PRIVATE lab_decoder)
  target_compile_definitions(module_encoder_test PRIVATE LAB_MODULE_HAVE_DECODER=1)
  add_test(NAME module.encoder.roundtrip COMMAND module_encoder_test roundtrip)
  set_tests_properties(module.encoder.roundtrip PROPERTIES TIMEOUT 300)
endif()
add_test(NAME module.encoder.cli
         COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py cli
                 --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_cli)
add_test(NAME module.encoder.g21k
         COMMAND ${_mod_py} ${_mod_dir}/tests/check_g21k.py
                 --encode $<TARGET_FILE:lab_module_encode> --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_g21k)
set_tests_properties(module.encoder.g21k PROPERTIES SKIP_RETURN_CODE 77)

# ---- writer / reader / cycles / loader (Python, stdlib only) ---------------
set(LAB_SNDPULSAR_DIR "$ENV{LAB_SNDPULSAR_DIR}" CACHE PATH
    "Optional read-only snd-pulsar checkout pinned at ff06f21 (outside all checkouts) for module.loader.upstream")
set(LAB_SNDPULSAR_FORK_DIR "$ENV{LAB_SNDPULSAR_FORK_DIR}" CACHE PATH
    "Optional read-only checkout of the owner's snd-pulsar fork, integration 6a1f116 (D-032), for *.upstream_fork")
foreach(_c IN ITEMS writer.build writer.deterministic writer.inspector writer.reader writer.negative
                    writer.no_scrambled cycles.model cycles.clock cycles.reject
                    loader.reimpl loader.reimpl_negative
                    noop.build noop.nop_literal noop.inspector noop.reader noop.cycles noop.reimpl)
  add_test(NAME module.${_c}
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py ${_c}
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_${_c}
                   --root ${PROJECT_SOURCE_DIR})
endforeach()
set_tests_properties(module.noop.nop_literal PROPERTIES SKIP_RETURN_CODE 77)
foreach(_c IN ITEMS loader.upstream encoder.sharc_dis noop.upstream)
  add_test(NAME module.${_c}
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py ${_c}
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_${_c}
                   --root ${PROJECT_SOURCE_DIR} --sndpulsar "${LAB_SNDPULSAR_DIR}" --pin ff06f21)
  set_tests_properties(module.${_c} PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
endforeach()
# The same against the fork (pin 6a1f116), plus the studio path Rack(board=PULSAR2) on DSP 3 (*.rack_fork).
foreach(_c IN ITEMS loader.upstream noop.upstream loader.rack noop.rack)
  add_test(NAME module.${_c}_fork
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py ${_c}
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_${_c}_fork
                   --root ${PROJECT_SOURCE_DIR} --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin 6a1f116)
  set_tests_properties(module.${_c}_fork PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 300)
endforeach()

# Executes relocated kernel words in the lab machine (contract v0.2 emulator).
if(TARGET lab_machine AND TARGET lab_decoder)
  add_executable(module_kernel_exec tests/kernel_exec.cpp)
  target_compile_options(module_kernel_exec PRIVATE ${LAB_MODULE_WARNINGS})
  target_link_libraries(module_kernel_exec PRIVATE lab_machine lab_decoder)
  add_test(NAME module.loader.exec
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py loader.exec
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_loader.exec
                   --root ${PROJECT_SOURCE_DIR} --exec $<TARGET_FILE:module_kernel_exec>)
  add_test(NAME module.noop.exec
           COMMAND ${_mod_py} ${_mod_dir}/tests/test_pipeline.py noop.exec
                   --encode $<TARGET_FILE:lab_module_encode> --work ${_mod_out}/t_noop.exec
                   --root ${PROJECT_SOURCE_DIR} --exec $<TARGET_FILE:module_kernel_exec>)
  add_test(NAME module.cycles.machine_steps
           COMMAND module_kernel_exec steps ${PROJECT_SOURCE_DIR}/integration/kernels/gain.tsv)
endif()

# ---- G4 kernel modules (MODULE-PACKAGING.md s.4; kernel list kernels/modules.tsv) --------
# Sources are assembled by the assembler lane's lab-asm --format obj (lab.obj.v1).
if(TARGET lab-asm)
  foreach(_c IN ITEMS build reader inspector reimpl negative cycles link upstream)
    add_test(NAME module.kmod.${_c}
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.${_c} --sndpulsar "${LAB_SNDPULSAR_DIR}"
                     --pin ff06f21)
    set_tests_properties(module.kmod.${_c} PROPERTIES TIMEOUT 600)
  endforeach()
  set_tests_properties(module.kmod.upstream PROPERTIES SKIP_RETURN_CODE 77)
  foreach(_c IN ITEMS upstream link rack)
    add_test(NAME module.kmod.${_c}_fork
             COMMAND ${_mod_py} ${_mod_dir}/tests/test_kmod.py ${_c} --asm $<TARGET_FILE:lab-asm>
                     --root ${PROJECT_SOURCE_DIR} --work ${_mod_out}/t_kmod.${_c}_fork
                     --sndpulsar "${LAB_SNDPULSAR_FORK_DIR}" --pin 6a1f116 --require-upstream)
    set_tests_properties(module.kmod.${_c}_fork PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 600)
  endforeach()
endif()
