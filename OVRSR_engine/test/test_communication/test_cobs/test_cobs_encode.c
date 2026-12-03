
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "unity.h"
#include "cobs.h"

/* =========================
 * encode: happy path
 * ========================= */

void test_encode_empty_payload_returns_single_marker_01(void) {
 uint8_t dummy_input[] = {0x00};
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(dummy_input, 0, encode_output, sizeof(encode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(1, output_length);
 TEST_ASSERT_EQUAL_HEX8(0x01, encode_output[0]);
}

void test_encode_single_block_without_zeros_returns_code_plus_data(void) {
 uint8_t input[] = {0x11, 0x22, 0x33};
 uint8_t expected[] = {0x04, 0x11, 0x22, 0x33};
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(input, sizeof(input), encode_output, sizeof(encode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(4, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, encode_output, 4);
}

void test_encode_zero_in_payload_starts_new_block(void) {
 uint8_t input[] = {0x11, 0x00, 0x22};
 uint8_t expected[] = {0x02, 0x11, 0x02, 0x22};
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(input, sizeof(input), encode_output, sizeof(encode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(4, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, encode_output, 4);
}

void test_encode_254_bytes_without_zero_starts_with_ff(void) {
 uint8_t input[254];
 uint8_t encode_output[256];
 size_t output_length = 999;

 memset(input, 0xA5, sizeof(input));

 bool ok = cobs_encode(input, sizeof(input), encode_output, sizeof(encode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(256, output_length);
 TEST_ASSERT_EQUAL_HEX8(0xFF, encode_output[0]);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(input, &encode_output[1], 254);
 TEST_ASSERT_EQUAL_HEX8(0x01, encode_output[255]);
}

/* =========================
 * encode: invalid and boundary
 * ========================= */

void test_encode_null_input_returns_false(void) {
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(NULL, 1, encode_output, sizeof(encode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_encode_null_output_returns_false(void) {
 uint8_t input[] = {0x11};
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(input, sizeof(input), NULL, sizeof(encode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_encode_null_output_length_returns_false(void) {
 uint8_t input[] = {0x11};
 uint8_t encode_output[64];

 bool ok = cobs_encode(input, sizeof(input), encode_output, sizeof(encode_output), NULL);

 TEST_ASSERT_FALSE(ok);
}

void test_encode_empty_payload_with_zero_capacity_returns_false(void) {
 uint8_t dummy_input[] = {0x11};
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(dummy_input, 0, encode_output, 0, &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_encode_payload_with_too_small_output_returns_false(void) {
 uint8_t input[] = {0x11};
 uint8_t encode_output[64];
 size_t output_length = 999;

 bool ok = cobs_encode(input, sizeof(input), encode_output, 1, &output_length);

 TEST_ASSERT_FALSE(ok);
}
