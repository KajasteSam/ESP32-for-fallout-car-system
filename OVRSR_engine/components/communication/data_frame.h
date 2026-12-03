#ifndef DATA_FRAME_H
#define DATA_FRAME_H


#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

typedef enum {
 FRAME_WAITING,
 FRAME_COMPLETE,
 FRAME_DROPPED_OVERFLOW
} frame_result_t;

typedef struct frame_data {
 uint8_t *buf;
 size_t capacity;
 size_t length;
 bool overflow;
} frame_collector_t;

void frame_collector_init(frame_collector_t *frame, uint8_t *buffer, size_t capacity);

void frame_collector_reset(frame_collector_t *frame);

frame_result_t frame_collector_push_byte(frame_collector_t *frame, uint8_t byte);


#endif