#include <unity.h>
 
void test_decode_single_block_without_zeros_returns_payload(void);
void test_decode_block_boundary_inserts_zero_between_blocks(void);
void test_decode_marker_01_returns_empty_payload(void);
void test_decode_ff_block_does_not_insert_zero(void);
void test_decode_empty_input_returns_false(void);
void test_decode_code_zero_returns_false(void);
void test_decode_code_exceeds_remaining_input_returns_false(void);
void test_decode_output_too_small_for_copy_returns_false(void);
void test_decode_output_too_small_for_inserted_zero_returns_false(void);
void test_decode_null_input_returns_false(void);
void test_decode_null_output_returns_false(void);
void test_decode_null_output_length_returns_false(void);

void test_encode_empty_payload_returns_single_marker_01(void);
void test_encode_single_block_without_zeros_returns_code_plus_data(void);
void test_encode_zero_in_payload_starts_new_block(void);
void test_encode_254_bytes_without_zero_starts_with_ff(void);
void test_encode_null_input_returns_false(void);
void test_encode_null_output_returns_false(void);
void test_encode_null_output_length_returns_false(void);
void test_encode_empty_payload_with_zero_capacity_returns_false(void);
void test_encode_payload_with_too_small_output_returns_false(void);

void test_roundtrip_encode_then_decode_restores_original_payload(void);

void setUp(void) {
 /*
  * Unity kutsuu tämän ennen jokaista testifunktiota.
  * Tähän laitetaan testien yhteinen alustus, jos sellaista myöhemmin tarvitaan.
  *
  * Esimerkki aiemmasta versiosta:
  *   memset(decode_output, 0, sizeof(decode_output));
  *   memset(encode_output, 0, sizeof(encode_output));
  *   memset(roundtrip_output, 0, sizeof(roundtrip_output));
  */
}

void tearDown(void) {
 /*
  * Unity kutsuu tämän jokaisen testifunktion jälkeen.
  * Tähän laitetaan yhteinen siivous, jos testit alkavat varata resursseja.
  *
  * Esimerkki aiemmasta versiosta:
  *   memset(decode_output, 0, sizeof(decode_output));
  *   memset(encode_output, 0, sizeof(encode_output));
  *   memset(roundtrip_output, 0, sizeof(roundtrip_output));
  */
}



void app_main(void) {
 UNITY_BEGIN();

 RUN_TEST(test_decode_single_block_without_zeros_returns_payload);
 RUN_TEST(test_decode_block_boundary_inserts_zero_between_blocks);
 RUN_TEST(test_decode_marker_01_returns_empty_payload);
 RUN_TEST(test_decode_ff_block_does_not_insert_zero);
 RUN_TEST(test_decode_empty_input_returns_false);
 RUN_TEST(test_decode_code_zero_returns_false);
 RUN_TEST(test_decode_code_exceeds_remaining_input_returns_false);
 RUN_TEST(test_decode_output_too_small_for_copy_returns_false);
 RUN_TEST(test_decode_output_too_small_for_inserted_zero_returns_false);
 RUN_TEST(test_decode_null_input_returns_false);
 RUN_TEST(test_decode_null_output_returns_false);
 RUN_TEST(test_decode_null_output_length_returns_false);

 RUN_TEST(test_encode_empty_payload_returns_single_marker_01);
 RUN_TEST(test_encode_single_block_without_zeros_returns_code_plus_data);
 RUN_TEST(test_encode_zero_in_payload_starts_new_block);
 RUN_TEST(test_encode_254_bytes_without_zero_starts_with_ff);
 RUN_TEST(test_encode_null_input_returns_false);
 RUN_TEST(test_encode_null_output_returns_false);
 RUN_TEST(test_encode_null_output_length_returns_false);
 RUN_TEST(test_encode_empty_payload_with_zero_capacity_returns_false);
 RUN_TEST(test_encode_payload_with_too_small_output_returns_false);

 RUN_TEST(test_roundtrip_encode_then_decode_restores_original_payload);

 UNITY_END();
}