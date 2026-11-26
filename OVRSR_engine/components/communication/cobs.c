#include "cobs.h"

bool cobs_encode(
 const uint8_t *input,
 size_t input_length,
 uint8_t *output,
 size_t output_capacity,
 size_t *output_length
) {
 // 1) Perusvalidointi
 if (input == NULL || output == NULL || output_length == NULL) {
  return false;
 }

 // 2) Tyhjä syöte: COBS-tuotos on yksi kooditavu 0x01
 // (eli "nollaa datatavua ennen seuraavaa nollaa")
 if (input_length == 0) {
  if (output_capacity < 1) {
   return false;
  }
  output[0] = 0x01;
  *output_length = 1;
  return true;
 }

 size_t in_index = 0;      // Missä kohdassa syötettä mennään
 size_t out_index = 0;     // Missä kohdassa outputia kirjoitetaan
 size_t code_index = 0;    // Missä nykyisen lohkon kooditavu sijaitsee
 uint8_t code = 1;         // Nykyisen lohkon pituuskoodi (1..255)

 // 3) Varaa ensimmäisen lohkon kooditavulle paikka
 if (out_index >= output_capacity) {
  return false;
 }
 output[out_index++] = 0x00;   // Täytetään oikea arvo myöhemmin
 code_index = 0;

 while (in_index < input_length) {
 uint8_t byte = input[in_index++];

 if (byte == 0x00) {
  // 4) Nolla päättää nykyisen lohkon:
  // kirjoitetaan lohkon kooditavu ja aloitetaan uusi lohko
  output[code_index] = code;
  code = 1;

  if (out_index >= output_capacity) {
   return false;
  }
  code_index = out_index;
  output[out_index++] = 0x00; // uuden lohkon koodipaikka
} else {
   // 5) Normaali datatavu: kirjoitetaan outputiin
   if (out_index >= output_capacity) {
    return false;
   }
   output[out_index++] = byte;
   code++;

   // 6) Jos lohko saavuttaa maksimin (255 => 254 datatavua),
   // lohko suljetaan väkisin ja aloitetaan uusi lohko
   if (code == 0xFF) {
    output[code_index] = code;
    code = 1;

    if (out_index >= output_capacity) {
     return false;
    }
    code_index = out_index;
    output[out_index++] = 0x00; // uuden lohkon koodipaikka
   }
  }
 }

 // 7) Sulje viimeinen lohko
 output[code_index] = code;

 // 8) Palauta tuotetun COBS-datan pituus
 *output_length = out_index;
 return true;
}


bool cobs_decode(
 const uint8_t *input,
 size_t input_length,
 uint8_t *output,
 size_t output_capacity,
 size_t *output_length
) {
 // 1) perusvalidointi
 if (input == NULL || output == NULL || output_length == NULL) {
  return false;
 }

 // 2) Tyhjä syöte on virheellinen se sisältää vähintään yhden kooditavun
 if (input_length == 0) {
  return false;
 }

 size_t in_index = 0;
 size_t out_index = 0;

 while (in_index < input_length) {
  uint8_t code = input[in_index++];

  // 3) koodi tavu ei saa olla 0
  if (code == 0x00) {
   return false;
  }

  //4) montako datatavua kopioidaan lohkosta
  size_t copy_count = (size_t)(code - 1);

  // 5) Tarkista, että syötteessä on riittävästi dataa
  if (in_index + copy_count > input_length) {
   return false;
  }

  // 6)Tarkista output kapasiteetti kopioinnille
  if (out_index + copy_count > output_capacity) {
   return false;
  }

  // 7) Kopioi lohkon datatavut
  for (size_t i = 0; i < copy_count; i++) {
   output[out_index++] = input[in_index++];
  }

  // 8 Lisää palautettu nolla tavu lohkojen väliin
  // jos kyseessä ei ole 0xFF lohko ja dataa on vielä jäljellä
  if (code != 0xFF && in_index < input_length) {
   if (out_index >= output_capacity) {
    return false;
   }
   output[out_index++] = 0x00;
  }
 }

 // 9) palauta dekoodatun datan pituus
 *output_length = out_index;
 return true;
}