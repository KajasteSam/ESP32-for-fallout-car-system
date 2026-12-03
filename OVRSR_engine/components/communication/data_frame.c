#include "data_frame.h"

void frame_collector_init(frame_collector_t *collector, uint8_t *buf, size_t capacity) {
 collector->buf = buf;
 collector->capacity = capacity;
 collector->length = 0;
 collector->overflow = false;
}

void frame_collector_reset(frame_collector_t *collector) {
 collector->length = 0;
 collector->overflow = false;
}

frame_result_t frame_collector_push_byte(frame_collector_t *collector, uint8_t byte) {
 if(byte != 0x00) {
  if (collector->length < collector->capacity) {
   collector->buf[collector->length++] = byte;
  } else {
   collector->overflow = true;
  }
  return FRAME_WAITING;
 }
 if (collector->overflow) {
  frame_collector_reset(collector);
  return FRAME_DROPPED_OVERFLOW;
 }
  if (collector->length == 0){
  return FRAME_WAITING;
 }
 
 return FRAME_COMPLETE;
}


