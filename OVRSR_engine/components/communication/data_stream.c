#include "data_stream.h"
#include "cobs.h"

bool stream_collector_init(stream_collector_t *stream, frame_collector_t *frame, uint8_t *buffer, size_t capacity, uint8_t *out_buffer, size_t out_capacity) {
 if (!stream || !frame || !buffer || !out_buffer) {
  return false;
 }
 if (capacity == 0 || out_capacity == 0) {
  return false;
 }

 stream->frame = frame;
 stream->decoder_out_buffer = out_buffer;
 stream->decoder_out_capacity = out_capacity;
 stream->payload_length = 0;

 frame_collector_init(frame, buffer, capacity);
 return true;
}

void stream_collector_reset(stream_collector_t *stream) {
 if (!stream || !stream->frame) {
  return;
 }
 frame_collector_reset(stream->frame);
 stream->payload_length = 0;
}

data_stream_result_t stream_collector_consume_byte(stream_collector_t *stream, uint8_t byte) {
  if (!stream || !stream->frame || !stream->decoder_out_buffer || stream->decoder_out_capacity == 0) {
  return DATA_STREAM_DROPPED;
 }

  frame_result_t data_result = frame_collector_push_byte(stream->frame, byte);

  if (data_result == FRAME_WAITING){
   return DATA_STREAM_WAITING;
  }

  if (data_result == FRAME_DROPPED_OVERFLOW) {
   stream->payload_length = 0;
   return DATA_STREAM_DROPPED;
  }
  
   size_t decoded_length = 0;
   bool ok = cobs_decode(stream->frame->buf, stream->frame->length, stream->decoder_out_buffer, stream->decoder_out_capacity, &decoded_length);
   
   if (!ok) {
    frame_collector_reset(stream->frame);
    stream->payload_length = 0;
    return DATA_STREAM_DROPPED;
   }

   stream->payload_length = decoded_length;
   frame_collector_reset(stream->frame);
   return DATA_STREAM_READY;
  
 }