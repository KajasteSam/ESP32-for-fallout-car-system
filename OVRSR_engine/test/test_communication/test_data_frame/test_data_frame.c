
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "unity.h"
#include "data_frame.h"

/* =========================
 * DATAFRAME: happy path
 * ========================= */

 void test_data_frame_happy_path(void) {
  frame_collector_t frame;
  frame_result_t returned_frame;
  uint8_t sending_data[] = {0x11, 0x22, 0x00};
  uint8_t buffer[3];
  // Initialize the frame with valid data for the happy path
 frame_collector_init(&frame, buffer, sizeof(buffer));

  // Simulate adding data to the frame and assert the expected results
  for (size_t i = 0; i < sizeof(sending_data); i++) {
   returned_frame = frame_collector_push_byte(&frame, sending_data[i]);
   if (sending_data[i] == 0x00) {
    TEST_ASSERT_EQUAL(FRAME_COMPLETE, returned_frame);
   } else {
    TEST_ASSERT_EQUAL(FRAME_WAITING, returned_frame);
   }
  }
  TEST_ASSERT_EQUAL_size_t(2, frame.length);
  TEST_ASSERT_EQUAL_HEX8(0x11, frame.buf[0]);
  TEST_ASSERT_EQUAL_HEX8(0x22, frame.buf[1]);

 }

 /* =========================
 * DATAFRAME: WAITING
 * ========================= */

 void test_data_frame_waiting(void) {
  frame_collector_t frame;
  frame_result_t last_returned_frame;
  uint8_t sending_data[] = {0x11, 0x22};
  uint8_t buffer[3];
  frame_collector_init(&frame, buffer, sizeof(buffer));

  for (size_t i = 0; i < sizeof(sending_data); i++) {
   last_returned_frame = frame_collector_push_byte(&frame, sending_data[i]);
   TEST_ASSERT_EQUAL(FRAME_WAITING, last_returned_frame);
  }

  TEST_ASSERT_EQUAL_size_t(2, frame.length);
  TEST_ASSERT_EQUAL_HEX8(0x11, frame.buf[0]);
  TEST_ASSERT_EQUAL_HEX8(0x22, frame.buf[1]);
  TEST_ASSERT_EQUAL(FRAME_WAITING, last_returned_frame);
 }

 /* =========================
 * DATAFRAME: OVERFLOW
 * ========================= */

 void test_data_frame_overflow(void) {
  frame_collector_t frame;
  frame_result_t last_returned_frame;
  uint8_t sending_data[] = {0x11, 0x22, 0x33, 0x44, 0x00};
  uint8_t buffer[3];
  frame_collector_init(&frame, buffer, sizeof(buffer));

  for (size_t i = 1; i < sizeof(sending_data)+1; i++) {
   last_returned_frame = frame_collector_push_byte(&frame, sending_data[i-1]);
   if(frame.length <= sizeof(buffer)) {
    TEST_ASSERT_EQUAL(FRAME_WAITING, last_returned_frame);
    TEST_ASSERT_FALSE(frame.overflow);
    TEST_ASSERT_EQUAL_size_t(i, frame.length);
   }
   else {
    TEST_ASSERT_EQUAL_size_t(sizeof(buffer), frame.length);
    TEST_ASSERT_TRUE(frame.overflow);
   }
  }
  TEST_ASSERT_EQUAL(FRAME_DROPPED_OVERFLOW, last_returned_frame);
  TEST_ASSERT_EQUAL_size_t(0, frame.length);
  TEST_ASSERT_FALSE(frame.overflow);
 }

