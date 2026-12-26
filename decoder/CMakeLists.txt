# SHARC Lab decoder lane (G1). Owned by the decoder worker.
add_library(lab_decoder STATIC src/decode.cpp)
target_link_libraries(lab_decoder PUBLIC lab_contract)
target_compile_options(lab_decoder PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)

add_executable(decoder_test tests/decoder_test.cpp)
target_link_libraries(decoder_test PRIVATE lab_decoder)
target_compile_options(decoder_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)

set(LAB_DECODER_CASES "${CMAKE_CURRENT_SOURCE_DIR}/cases.tsv")
add_test(NAME decoder.valid COMMAND decoder_test valid "${LAB_DECODER_CASES}")
add_test(NAME decoder.invalid COMMAND decoder_test invalid "${LAB_DECODER_CASES}")
add_test(NAME decoder.sweep COMMAND decoder_test sweep "${LAB_DECODER_CASES}")
add_test(NAME decoder.tsv_format
         COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/tests/check_cases.py" "${LAB_DECODER_CASES}")
