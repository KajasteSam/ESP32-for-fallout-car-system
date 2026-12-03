
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "unity.h"
#include "cobs.h"

/* =========================
 * decode: happy path
 * ========================= */

void test_decode_single_block_without_zeros_returns_payload(void) {
 uint8_t input[] = {0x04, 0x11, 0x22, 0x33};
 uint8_t expected[] = {0x11, 0x22, 0x33};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(3, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, decode_output, 3);
}

void test_decode_block_boundary_inserts_zero_between_blocks(void) {
 uint8_t input[] = {0x03, 0x11, 0x22, 0x02, 0x33};
 uint8_t expected[] = {0x11, 0x22, 0x00, 0x33};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(4, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, decode_output, 4);
}

void test_decode_marker_01_returns_empty_payload(void) {
 uint8_t input[] = {0x01};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(0, output_length);
}

void test_decode_ff_block_does_not_insert_zero(void) {
 uint8_t input[255];
 uint8_t output[254];
 uint8_t expected[254];
 size_t output_length = 999;

 input[0] = 0xFF;
 for (size_t i = 1; i < 255; i++) {
  input[i] = 0xA5;
  expected[i - 1] = 0xA5;
 }

 bool ok = cobs_decode(input, sizeof(input), output, sizeof(output), &output_length);

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(254, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, output, 254);
}

/* =========================
 * decode: boundary and invalid
 * ========================= */

void test_decode_empty_input_returns_false(void) {
 uint8_t input[] = {0x01};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, 0, decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_code_zero_returns_false(void) {
 uint8_t input[] = {0x00, 0x01};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_code_exceeds_remaining_input_returns_false(void) {
 uint8_t input[] = {0x03, 0x11};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_output_too_small_for_copy_returns_false(void) {
 uint8_t input[] = {0x03, 0x11, 0x22};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, 1, &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_output_too_small_for_inserted_zero_returns_false(void) {
 uint8_t input[] = {0x02, 0x11, 0x01};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), decode_output, 1, &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_null_input_returns_false(void) {
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(NULL, 1, decode_output, sizeof(decode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_null_output_returns_false(void) {
 uint8_t input[] = {0x01};
 uint8_t decode_output[64];
 size_t output_length = 999;

 bool ok = cobs_decode(input, sizeof(input), NULL, sizeof(decode_output), &output_length);

 TEST_ASSERT_FALSE(ok);
}

void test_decode_null_output_length_returns_false(void) {
 uint8_t input[] = {0x01};
 uint8_t decode_output[64];

 bool ok = cobs_decode(input, sizeof(input), decode_output, sizeof(decode_output), NULL);

 TEST_ASSERT_FALSE(ok);
}
