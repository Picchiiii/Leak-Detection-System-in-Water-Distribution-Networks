// ------------------------------
// Single Flow Sensor on D6 using PCINT
// ------------------------------

#define FLOW_PIN 6    // Actual Arduino pin

volatile unsigned long pulseCount = 0;

float pulsesToLPM(unsigned long pulses) {
  return pulses / 7.5;  // Calibration
}

void setup() {
  Serial.begin(9600);

  pinMode(FLOW_PIN, INPUT);

  // Enable Pin Change Interrupts for PORTD (pins 0–7)
  PCICR |= (1 << PCIE2);

  // D6 = PD6 = PCINT22 = bit 6 of PCMSK2
  PCMSK2 |= (1 << PCINT22 % 8);       // correct bit inside PCMSK2
  // OR simply: PCMSK2 |= (1 << PCINT6);

  Serial.println("Flow Monitoring Started...\n");
}

ISR(PCINT2_vect) {
  static uint8_t last = 0;
  uint8_t now = PIND;

  // Detect rising edge
  if ((now & (1 << PD6)) && !(last & (1 << PD6)))
    pulseCount++;

  last = now;
}

void loop() {
  static unsigned long lastMillis = 0;

  if (millis() - lastMillis >= 3000) {
    lastMillis = millis();

    noInterrupts();
    unsigned long pulses = pulseCount;
    pulseCount = 0;
    interrupts();

    float flowRate = pulsesToLPM(pulses);

    Serial.print("Flow rate: ");
    Serial.print(flowRate, 2);
    Serial.println(" L/min\n");
  }
}
