#include <unity.h>
 
void test_decode_single_block_without_zeros_returns_payload(void);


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


 UNITY_END();
}