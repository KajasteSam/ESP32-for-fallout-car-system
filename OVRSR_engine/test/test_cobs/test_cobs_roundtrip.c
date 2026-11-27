#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "unity.h"
#include "cobs.h"

/* =========================
 * invariant: roundtrip
 * ========================= */

void test_roundtrip_encode_then_decode_restores_original_payload(void) {
 uint8_t input[] = {0x11, 0x00, 0x22, 0x00, 0x33, 0x44};
 uint8_t encoded[64];
 uint8_t roundtrip_output[64];
 size_t encoded_length = 999;
 size_t decoded_length = 999;

 bool encode_ok = cobs_encode(input, sizeof(input), encoded, sizeof(encoded), &encoded_length);
 bool decode_ok = cobs_decode(encoded, encoded_length, roundtrip_output, sizeof(roundtrip_output), &decoded_length);

 TEST_ASSERT_TRUE(encode_ok);
 TEST_ASSERT_TRUE(decode_ok);
 TEST_ASSERT_EQUAL_size_t(sizeof(input), decoded_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(input, roundtrip_output, decoded_length);
}