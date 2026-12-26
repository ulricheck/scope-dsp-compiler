# SHARC Lab decoder lane (G1, G3). Owned by the decoder worker.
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

# G3: contract v0.2 decoder (lab::v2::decode).
target_sources(lab_decoder PRIVATE src/decode_v2.cpp)
add_executable(decoder_v2_test tests/decoder_v2_test.cpp)
target_link_libraries(decoder_v2_test PRIVATE lab_decoder)
target_compile_options(decoder_v2_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V2 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v2.tsv")
add_test(NAME decoder.v2.valid COMMAND decoder_v2_test valid "${LAB_DECODER_CASES_V2}")
add_test(NAME decoder.v2.invalid COMMAND decoder_v2_test invalid "${LAB_DECODER_CASES_V2}")
add_test(NAME decoder.v2.sweep COMMAND decoder_v2_test sweep "${LAB_DECODER_CASES_V2}")
