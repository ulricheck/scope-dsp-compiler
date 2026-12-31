# SHARC Lab decoder lane (G1, G3, G3b, G3c, G3d, G3e, G3f, G3g, G3h, G3i, G3j, G3k, G3l). Owned by the decoder worker.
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

# G3b: contract v0.3 decoder (lab::v3::decode).
target_sources(lab_decoder PRIVATE src/decode_v3.cpp)
add_executable(decoder_v3_test tests/decoder_v3_test.cpp)
target_link_libraries(decoder_v3_test PRIVATE lab_decoder)
target_compile_options(decoder_v3_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V3 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v3.tsv")
add_test(NAME decoder.v3.valid COMMAND decoder_v3_test valid "${LAB_DECODER_CASES_V3}")
add_test(NAME decoder.v3.invalid COMMAND decoder_v3_test invalid "${LAB_DECODER_CASES_V3}")
add_test(NAME decoder.v3.sweep COMMAND decoder_v3_test sweep "${LAB_DECODER_CASES_V3}")

# G3c: contract v0.4 decoder (lab::v4::decode, D-022).
target_sources(lab_decoder PRIVATE src/decode_v4.cpp)
add_executable(decoder_v4_test tests/decoder_v4_test.cpp)
target_link_libraries(decoder_v4_test PRIVATE lab_decoder)
target_compile_options(decoder_v4_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V4 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v4.tsv")
add_test(NAME decoder.v4.valid COMMAND decoder_v4_test valid "${LAB_DECODER_CASES_V4}")
add_test(NAME decoder.v4.invalid COMMAND decoder_v4_test invalid "${LAB_DECODER_CASES_V4}")
add_test(NAME decoder.v4.sweep COMMAND decoder_v4_test sweep "${LAB_DECODER_CASES_V4}")
add_test(NAME decoder.v4.v3_equiv COMMAND decoder_v4_test v3_equiv "${LAB_DECODER_CASES_V4}")

# G3d: contract v0.5 decoder (lab::v5::decode, D-023).
target_sources(lab_decoder PRIVATE src/decode_v5.cpp)
add_executable(decoder_v5_test tests/decoder_v5_test.cpp)
target_link_libraries(decoder_v5_test PRIVATE lab_decoder)
target_compile_options(decoder_v5_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V5 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v5.tsv")
add_test(NAME decoder.v5.valid COMMAND decoder_v5_test valid "${LAB_DECODER_CASES_V5}")
add_test(NAME decoder.v5.invalid COMMAND decoder_v5_test invalid "${LAB_DECODER_CASES_V5}")
add_test(NAME decoder.v5.sweep COMMAND decoder_v5_test sweep "${LAB_DECODER_CASES_V5}")
add_test(NAME decoder.v5.v4_equiv COMMAND decoder_v5_test v4_equiv "${LAB_DECODER_CASES_V5}")

# G3e: contract v0.6 decoder (lab::v6::decode, D-024).
target_sources(lab_decoder PRIVATE src/decode_v6.cpp)
add_executable(decoder_v6_test tests/decoder_v6_test.cpp)
target_link_libraries(decoder_v6_test PRIVATE lab_decoder)
target_compile_options(decoder_v6_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V6 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v6.tsv")
add_test(NAME decoder.v6.valid COMMAND decoder_v6_test valid "${LAB_DECODER_CASES_V6}")
add_test(NAME decoder.v6.invalid COMMAND decoder_v6_test invalid "${LAB_DECODER_CASES_V6}")
add_test(NAME decoder.v6.sweep COMMAND decoder_v6_test sweep "${LAB_DECODER_CASES_V6}")
add_test(NAME decoder.v6.v5_equiv COMMAND decoder_v6_test v5_equiv "${LAB_DECODER_CASES_V6}")

# G3f: contract v0.7 decoder (lab::v7::decode, D-025).
target_sources(lab_decoder PRIVATE src/decode_v7.cpp)
add_executable(decoder_v7_test tests/decoder_v7_test.cpp)
target_link_libraries(decoder_v7_test PRIVATE lab_decoder)
target_compile_options(decoder_v7_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V7 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v7.tsv")
add_test(NAME decoder.v7.valid COMMAND decoder_v7_test valid "${LAB_DECODER_CASES_V7}")
add_test(NAME decoder.v7.invalid COMMAND decoder_v7_test invalid "${LAB_DECODER_CASES_V7}")
add_test(NAME decoder.v7.sweep COMMAND decoder_v7_test sweep "${LAB_DECODER_CASES_V7}")
add_test(NAME decoder.v7.v6_equiv COMMAND decoder_v7_test v6_equiv "${LAB_DECODER_CASES_V7}")

# G3g: contract v0.8 decoder (lab::v8::decode, D-027).
target_sources(lab_decoder PRIVATE src/decode_v8.cpp)
add_executable(decoder_v8_test tests/decoder_v8_test.cpp)
target_link_libraries(decoder_v8_test PRIVATE lab_decoder)
target_compile_options(decoder_v8_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V8 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v8.tsv")
add_test(NAME decoder.v8.valid COMMAND decoder_v8_test valid "${LAB_DECODER_CASES_V8}")
add_test(NAME decoder.v8.invalid COMMAND decoder_v8_test invalid "${LAB_DECODER_CASES_V8}")
add_test(NAME decoder.v8.sweep COMMAND decoder_v8_test sweep "${LAB_DECODER_CASES_V8}")
add_test(NAME decoder.v8.v7_equiv COMMAND decoder_v8_test v7_equiv "${LAB_DECODER_CASES_V8}")

# G3h: contract v0.9 decoder (lab::v9::decode, D-029).
target_sources(lab_decoder PRIVATE src/decode_v9.cpp)
add_executable(decoder_v9_test tests/decoder_v9_test.cpp)
target_link_libraries(decoder_v9_test PRIVATE lab_decoder)
target_compile_options(decoder_v9_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V9 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v9.tsv")
add_test(NAME decoder.v9.valid COMMAND decoder_v9_test valid "${LAB_DECODER_CASES_V9}")
add_test(NAME decoder.v9.invalid COMMAND decoder_v9_test invalid "${LAB_DECODER_CASES_V9}")
add_test(NAME decoder.v9.sweep COMMAND decoder_v9_test sweep "${LAB_DECODER_CASES_V9}")
add_test(NAME decoder.v9.v8_equiv COMMAND decoder_v9_test v8_equiv "${LAB_DECODER_CASES_V9}")

# G3i: contract v0.10 decoder (lab::v10::decode, D-030).
target_sources(lab_decoder PRIVATE src/decode_v10.cpp)
add_executable(decoder_v10_test tests/decoder_v10_test.cpp)
target_link_libraries(decoder_v10_test PRIVATE lab_decoder)
target_compile_options(decoder_v10_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V10 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v10.tsv")
add_test(NAME decoder.v10.valid COMMAND decoder_v10_test valid "${LAB_DECODER_CASES_V10}")
add_test(NAME decoder.v10.invalid COMMAND decoder_v10_test invalid "${LAB_DECODER_CASES_V10}")
add_test(NAME decoder.v10.sweep COMMAND decoder_v10_test sweep "${LAB_DECODER_CASES_V10}")
add_test(NAME decoder.v10.v9_equiv COMMAND decoder_v10_test v9_equiv "${LAB_DECODER_CASES_V10}")

# G3j: contract v0.11 decoder (lab::v11::decode, D-033).
target_sources(lab_decoder PRIVATE src/decode_v11.cpp)
add_executable(decoder_v11_test tests/decoder_v11_test.cpp)
target_link_libraries(decoder_v11_test PRIVATE lab_decoder)
target_compile_options(decoder_v11_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V11 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v11.tsv")
add_test(NAME decoder.v11.valid COMMAND decoder_v11_test valid "${LAB_DECODER_CASES_V11}")
add_test(NAME decoder.v11.invalid COMMAND decoder_v11_test invalid "${LAB_DECODER_CASES_V11}")
add_test(NAME decoder.v11.sweep COMMAND decoder_v11_test sweep "${LAB_DECODER_CASES_V11}")
add_test(NAME decoder.v11.v10_equiv COMMAND decoder_v11_test v10_equiv "${LAB_DECODER_CASES_V11}")

# G3k: contract v0.13 decoder (lab::v13::decode, D-042). cases_v13.tsv holds the new rows;
# cases_v11.tsv is the regression table; the asm21k probe_ext fixtures are the acceptance corpus.
target_sources(lab_decoder PRIVATE src/decode_v13.cpp)
add_executable(decoder_v13_test tests/decoder_v13_test.cpp)
target_link_libraries(decoder_v13_test PRIVATE lab_decoder)
target_compile_options(decoder_v13_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V13 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v13.tsv")
set(LAB_DECODER_PROBE_EXT "${PROJECT_SOURCE_DIR}/research/g21k/fixtures")
foreach(mode valid invalid sweep v11_equiv fixtures)
  add_test(NAME decoder.v13.${mode}
           COMMAND decoder_v13_test ${mode} "${LAB_DECODER_CASES_V13}" "${LAB_DECODER_CASES_V11}" "${LAB_DECODER_PROBE_EXT}")
endforeach()

# G3l: contract v0.16 decoder (lab::v16::decode, D-051): lab::v13::decode plus COND 8 (SZ) / 24 (NOT SZ).
# cases_v16.tsv holds the new rows; every decoder cases*.tsv in this folder seeds the sweeps.
target_sources(lab_decoder PRIVATE src/decode_v16.cpp)
add_executable(decoder_v16_test tests/decoder_v16_test.cpp)
target_link_libraries(decoder_v16_test PRIVATE lab_decoder)
target_compile_options(decoder_v16_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V16 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v16.tsv")
foreach(mode valid invalid sweep v13_equiv)
  add_test(NAME decoder.v16.${mode}
           COMMAND decoder_v16_test ${mode} "${LAB_DECODER_CASES_V16}" "${CMAKE_CURRENT_SOURCE_DIR}")
endforeach()

# G3m: contract v0.17 decoder (lab::v17::decode, D-053): lab::v16::decode plus MODE1 = DM(<addr32>) (Type 14)
# and BIT SET / CLR MODE1 (Type 18). cases_v17.tsv holds the new rows; the asm21k fixtures are cross-checked.
target_sources(lab_decoder PRIVATE src/decode_v17.cpp)
add_executable(decoder_v17_test tests/decoder_v17_test.cpp)
target_link_libraries(decoder_v17_test PRIVATE lab_decoder)
target_compile_options(decoder_v17_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
set(LAB_DECODER_CASES_V17 "${CMAKE_CURRENT_SOURCE_DIR}/cases_v17.tsv")
foreach(mode valid invalid sweep v16_equiv manual fixtures)
  add_test(NAME decoder.v17.${mode}
           COMMAND decoder_v17_test ${mode} "${LAB_DECODER_CASES_V17}" "${CMAKE_CURRENT_SOURCE_DIR}"
                   "${PROJECT_SOURCE_DIR}/research/g21k/fixtures")
endforeach()

# ASYNC-PADS.md §8 OPEN-1: Type 14 loads decode the same for every 32-bit ADDR (type-3 input<i> relocation).
add_executable(decoder_v17_reloc_test tests/decoder_v17_reloc_test.cpp)
target_link_libraries(decoder_v17_reloc_test PRIVATE lab_decoder)
target_compile_options(decoder_v17_reloc_test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
add_test(NAME decoder.v17.type14_reloc
         COMMAND decoder_v17_reloc_test "${PROJECT_SOURCE_DIR}/research/g21k/fixtures")
