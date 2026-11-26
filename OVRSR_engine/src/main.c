#include <stdio.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"

static const char *TAG = "OVRSR_ENGINE";

void app_main(void)
{
  int counter = 0;

    ESP_LOGI(TAG, "OVRSR Engine started");

    while (1) {
      ESP_LOGI(TAG, "running...");
      ESP_LOGI(TAG, "counter: %d", counter++);
      ESP_LOGI(TAG, "one second");

      vTaskDelay(pdMS_TO_TICKS(1000));
    }
}