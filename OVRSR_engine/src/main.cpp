#include <Arduino.h>

// put function declarations here:
int myFunction(int, int);
unsigned long previous = 0;
int interval = 1000;
int counter = 0;
int printstatus(int counter) 
{
  Serial.println("Running...");
  Serial.print("Counter: ");
  Serial.println(counter++);
  return counter;
}
void setup() {
  // put your setup code here, to run once:
  Serial.begin(115200);
  Serial.println("OVRSR Engine started");
}

void loop() {
  counter = printstatus(counter);
  if (millis() - previous >= interval) {
    previous = millis();
    Serial.println("one second");
  }
  delay(1000);
}
