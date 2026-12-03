#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "unity.h"
#include "data_stream.h"

void test_data_stream_init_valid_succeeds(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 uint8_t frame_buf[8];
 uint8_t out_buf[8];

 bool ok = stream_collector_init(
  &stream,
  &frame,
  frame_buf,
  sizeof(frame_buf),
  out_buf,
  sizeof(out_buf)
 );

 TEST_ASSERT_TRUE(ok);
 TEST_ASSERT_EQUAL_size_t(0, stream.payload_length);
 TEST_ASSERT_EQUAL_size_t(0, frame.length);
 TEST_ASSERT_FALSE(frame.overflow);
}

void test_data_stream_init_invalid_args_fail(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 uint8_t frame_buf[8];
 uint8_t out_buf[8];

 TEST_ASSERT_FALSE(stream_collector_init(NULL, &frame, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));
 TEST_ASSERT_FALSE(stream_collector_init(&stream, NULL, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));
 TEST_ASSERT_FALSE(stream_collector_init(&stream, &frame, NULL, sizeof(frame_buf), out_buf, sizeof(out_buf)));
 TEST_ASSERT_FALSE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), NULL, sizeof(out_buf)));
 TEST_ASSERT_FALSE(stream_collector_init(&stream, &frame, frame_buf, 0, out_buf, sizeof(out_buf)));
 TEST_ASSERT_FALSE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), out_buf, 0));
}

void test_data_stream_happy_path(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 data_stream_result_t result = DATA_STREAM_DROPPED;
 uint8_t expected[] = {0x11, 0x22};
 uint8_t frame_buf[10];
 uint8_t out_buf[10];
 uint8_t cobs_frame[] = {0x03, 0x11, 0x22, 0x00};

 TEST_ASSERT_TRUE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));

 for (size_t i = 0; i < sizeof(cobs_frame); i++) {
  result = stream_collector_consume_byte(&stream, cobs_frame[i]);
  if (i < (sizeof(cobs_frame) - 1)) {
   TEST_ASSERT_EQUAL(DATA_STREAM_WAITING, result);
  }
 }

 TEST_ASSERT_EQUAL(DATA_STREAM_READY, result);
 TEST_ASSERT_EQUAL_size_t(sizeof(expected), stream.payload_length);
 TEST_ASSERT_EQUAL_UINT8_ARRAY(expected, out_buf, sizeof(expected));
 TEST_ASSERT_EQUAL_size_t(0, frame.length);
 TEST_ASSERT_FALSE(frame.overflow);
}

void test_data_stream_waiting_without_delimiter(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 data_stream_result_t result = DATA_STREAM_DROPPED;
 uint8_t frame_buf[10];
 uint8_t out_buf[10];
 uint8_t cobs_bytes[] = {0x03, 0x11, 0x22};

 TEST_ASSERT_TRUE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));

 for (size_t i = 0; i < sizeof(cobs_bytes); i++) {
  result = stream_collector_consume_byte(&stream, cobs_bytes[i]);
  TEST_ASSERT_EQUAL(DATA_STREAM_WAITING, result);
 }

 TEST_ASSERT_EQUAL(DATA_STREAM_WAITING, result);
 TEST_ASSERT_EQUAL_size_t(0, stream.payload_length);
 TEST_ASSERT_EQUAL_size_t(sizeof(cobs_bytes), frame.length);
 TEST_ASSERT_FALSE(frame.overflow);
}

void test_data_stream_dropped_on_overflow(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 data_stream_result_t result = DATA_STREAM_WAITING;
 uint8_t frame_buf[3];
 uint8_t out_buf[10];
 uint8_t bytes[] = {0x11, 0x22, 0x33, 0x44, 0x00};

 TEST_ASSERT_TRUE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));

 for (size_t i = 0; i < sizeof(bytes); i++) {
  result = stream_collector_consume_byte(&stream, bytes[i]);
  if (i < (sizeof(bytes) - 1)) {
   TEST_ASSERT_EQUAL(DATA_STREAM_WAITING, result);
  }
 }

 TEST_ASSERT_EQUAL(DATA_STREAM_DROPPED, result);
 TEST_ASSERT_EQUAL_size_t(0, stream.payload_length);
 TEST_ASSERT_EQUAL_size_t(0, frame.length);
 TEST_ASSERT_FALSE(frame.overflow);
}

void test_data_stream_dropped_on_decode_failure(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 data_stream_result_t result = DATA_STREAM_WAITING;
 uint8_t frame_buf[10];
 uint8_t out_buf[10];
 uint8_t invalid_cobs_frame[] = {0x03, 0x11, 0x00};

 TEST_ASSERT_TRUE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));

 for (size_t i = 0; i < sizeof(invalid_cobs_frame); i++) {
  result = stream_collector_consume_byte(&stream, invalid_cobs_frame[i]);
 }

 TEST_ASSERT_EQUAL(DATA_STREAM_DROPPED, result);
 TEST_ASSERT_EQUAL_size_t(0, stream.payload_length);
 TEST_ASSERT_EQUAL_size_t(0, frame.length);
 TEST_ASSERT_FALSE(frame.overflow);
}

void test_data_stream_consume_guard_invalid_stream_returns_dropped(void) {
 data_stream_result_t result = stream_collector_consume_byte(NULL, 0x11);
 TEST_ASSERT_EQUAL(DATA_STREAM_DROPPED, result);
}

void test_data_stream_reset_clears_state(void) {
 stream_collector_t stream;
 frame_collector_t frame;
 uint8_t frame_buf[10];
 uint8_t out_buf[10];
 uint8_t cobs_bytes[] = {0x03, 0x11};

 TEST_ASSERT_TRUE(stream_collector_init(&stream, &frame, frame_buf, sizeof(frame_buf), out_buf, sizeof(out_buf)));

 for (size_t i = 0; i < sizeof(cobs_bytes); i++) {
  TEST_ASSERT_EQUAL(DATA_STREAM_WAITING, stream_collector_consume_byte(&stream, cobs_bytes[i]));
 }

 TEST_ASSERT_TRUE(frame.length > 0);
 stream_collector_reset(&stream);
 TEST_ASSERT_EQUAL_size_t(0, stream.payload_length);
 TEST_ASSERT_EQUAL_size_t(0, frame.length);
 TEST_ASSERT_FALSE(frame.overflow);
}
