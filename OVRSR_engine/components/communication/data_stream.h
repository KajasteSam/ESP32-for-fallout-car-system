#ifndef DATA_STREAM_H
#define DATA_STREAM_H

#include <stdint.h>
#include <stddef.h>
#include "data_frame.h"

typedef enum {
 DATA_STREAM_WAITING,
 DATA_STREAM_READY,
 DATA_STREAM_DROPPED
} data_stream_result_t;

typedef struct data_stream {
 frame_collector_t *frame;
 uint8_t *decoder_out_buffer;
 size_t decoder_out_capacity;
 size_t payload_length;
} stream_collector_t;

bool stream_collector_init(stream_collector_t *stream, frame_collector_t *frame, uint8_t *buffer, size_t buffer_capacity, uint8_t *decoder_out_buffer, size_t decoder_out_capacity);

void stream_collector_reset(stream_collector_t *stream);

data_stream_result_t stream_collector_consume_byte(stream_collector_t *stream, uint8_t byte);

#endif // DATA_STREAM_H
