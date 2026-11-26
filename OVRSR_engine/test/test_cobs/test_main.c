#include <unity.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>

#include "cobs.h"

// Globaali testipuskuri - setUp alustaa, tearDown siivoo
static uint8_t test_output[64];

void setUp(void) {
 // Alustetaan testipuskuri ennen jokaista testiä
 // Näin varmistetaan että edellisen testin data ei jää seuraavaan
 memset(test_output, 0, sizeof(test_output));
}

void tearDown(void) {
 // Varmista että puskuri on puhdas testin jälkeen
 // Tämä ei ole tarpeellinen tässä, mutta näyttää periaatteen
 memset(test_output, 0, sizeof(test_output));
 // TODO: tarvittaessa siivous jokaisen testin jälkeen
}

/* =========================
 * Onnistuvat decode-tapaukset
 * ========================= */

void test_decode_single_block_no_zeros_succeeds(void) {
 uint8_t input[] = {0x04, 0x11, 0x22, 0x33};
 uint8_t expected[] = {0x11, 0x22, 0x33};
 size_t output_length = 999;
 bool isok = cobs_decode(input, sizeof(input), test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_TRUE(isok);
 TEST_ASSERT_EQUAL(3, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(
  expected,
  test_output,
  3
 );

}

void test_decode_restores_zero_between_blocks_succeeds(void) {
 uint8_t input[] = {0x03, 0x11, 0x22, 0x02,0x33};
 uint8_t expected[] = {0x11, 0x22, 0x00,0x33};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_TRUE(isok);
 TEST_ASSERT_EQUAL(4, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(
  expected,
  test_output,
  4
 );
}

void test_decode_empty_payload_marker_01_succeeds(void) {
 uint8_t input[] ={0x01};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_TRUE(isok);
 TEST_ASSERT_EQUAL(0, output_length);
}

void test_decode_ff_block_does_not_insert_zero_succeeds(void) {
 uint8_t input[255];   // 1 kooditavu + 254 dataa-tavua
 uint8_t output[254];
 uint8_t expected[254];
 input[0] = 0xFF;
 for (int i = 1; i < 255; i++) {
  input[i] = 0xA5;
  expected[i - 1] = 0xA5;
 }
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), output, sizeof(output), &output_length);

 TEST_ASSERT_TRUE(isok);
 TEST_ASSERT_EQUAL_size_t(254, output_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, output, 254);
}

/* =========================
 * Virheelliset decode-tapaukset
 * ========================= */

void test_decode_empty_input_fails(void) {
 uint8_t input[] = {0x01};
 size_t output_length = 999;

 bool isok = cobs_decode(input, 0, test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_FALSE(isok);
}

void test_decode_code_zero_fails(void) {
 // TODO:
 // Syöte alkaa 0x00 -> return false
 uint8_t input[] = {0x00, 0x01};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_FALSE(isok);
}

void test_decode_code_exceeds_remaining_input_fails(void) {
 // TODO:
 // Kooditavu vaatii enemmän dataa kuin syötteessä on
 uint8_t input[] = {0x03, 0x11};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_FALSE(isok);
}

/* =========================
 * Puskurirajat ja argumentit
 * ========================= */

void test_decode_output_too_small_for_copy_fails(void) {
 // TODO:
 // output_capacity liian pieni datan kopiointiin
 uint8_t input[] = {0x03, 0x11, 0x22};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), test_output, 1, &output_length);

 TEST_ASSERT_FALSE(isok);
}

void test_decode_output_too_small_for_inserted_zero_fails(void) {
 // TODO:
 // output_capacity riittää kopiointiin mutta ei välinollan lisäämiseen
 uint8_t input[] = {0x02, 0x11, 0x01};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), test_output, 1, &output_length);

 TEST_ASSERT_FALSE(isok);
}

void test_decode_null_input_fails(void) {
 // TODO:
 // input == NULL -> false
 size_t output_length = 999;

 bool isok = cobs_decode(NULL, 1, test_output, sizeof(test_output), &output_length);

 TEST_ASSERT_FALSE(isok);
}

void test_decode_null_output_fails(void) {
 // TODO:
 // output == NULL -> false
 uint8_t input[] = {0x01};
 size_t output_length = 999;

 bool isok = cobs_decode(input, sizeof(input), NULL, sizeof(test_output), &output_length);

 TEST_ASSERT_FALSE(isok);
}

void test_decode_null_output_length_fails(void) {
 // TODO:
 // output_length == NULL -> false
 uint8_t input[] = {0x01};

 bool isok = cobs_decode(input, sizeof(input), test_output, sizeof(test_output), NULL);

 TEST_ASSERT_FALSE(isok);
}

void app_main(void) {
 UNITY_BEGIN();

 // Onnistuvat tapaukset
 RUN_TEST(test_decode_single_block_no_zeros_succeeds);
 RUN_TEST(test_decode_restores_zero_between_blocks_succeeds);
 RUN_TEST(test_decode_empty_payload_marker_01_succeeds);
 RUN_TEST(test_decode_ff_block_does_not_insert_zero_succeeds);

 // Virheelliset tapaukset
 RUN_TEST(test_decode_empty_input_fails);
 RUN_TEST(test_decode_code_zero_fails);
 RUN_TEST(test_decode_code_exceeds_remaining_input_fails);

 // Puskurirajat ja argumentit
 RUN_TEST(test_decode_output_too_small_for_copy_fails);
 RUN_TEST(test_decode_output_too_small_for_inserted_zero_fails);
 RUN_TEST(test_decode_null_input_fails);
 RUN_TEST(test_decode_null_output_fails);
 RUN_TEST(test_decode_null_output_length_fails);

 UNITY_END();
}