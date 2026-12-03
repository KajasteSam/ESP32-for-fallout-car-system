#include <unity.h>
 
void test_data_frame_overflow(void);
void test_data_frame_waiting(void);
void test_data_frame_happy_path(void);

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

 RUN_TEST(test_data_frame_overflow);
 RUN_TEST(test_data_frame_waiting);
 RUN_TEST(test_data_frame_happy_path);


 UNITY_END();
}