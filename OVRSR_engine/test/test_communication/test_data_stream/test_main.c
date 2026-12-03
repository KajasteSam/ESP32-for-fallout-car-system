#include <unity.h>
 
void test_data_stream_init_valid_succeeds(void);
void test_data_stream_init_invalid_args_fail(void);
void test_data_stream_happy_path(void);
void test_data_stream_waiting_without_delimiter(void);
void test_data_stream_dropped_on_overflow(void);
void test_data_stream_dropped_on_decode_failure(void);
void test_data_stream_consume_guard_invalid_stream_returns_dropped(void);
void test_data_stream_reset_clears_state(void);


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

 RUN_TEST(test_data_stream_init_valid_succeeds);
 RUN_TEST(test_data_stream_init_invalid_args_fail);
 RUN_TEST(test_data_stream_happy_path);
 RUN_TEST(test_data_stream_waiting_without_delimiter);
 RUN_TEST(test_data_stream_dropped_on_overflow);
 RUN_TEST(test_data_stream_dropped_on_decode_failure);
 RUN_TEST(test_data_stream_consume_guard_invalid_stream_returns_dropped);
 RUN_TEST(test_data_stream_reset_clears_state);


 UNITY_END();
}