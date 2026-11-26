#ifndef COBS_H
#define COBS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>


bool cobs_encode(
 const uint8_t *input,
 size_t input_length,
 uint8_t *output,
 size_t output_capacity,
 size_t *output_length
);

bool cobs_decode(
 const uint8_t *input,
 size_t input_length,
 uint8_t *output,
 size_t output_capacity,
 size_t *output_length
);

#endif