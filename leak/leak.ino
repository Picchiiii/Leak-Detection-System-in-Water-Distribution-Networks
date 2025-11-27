// ------------------------------
// 3 Flow Sensors on Digital Pins
// Using Pin Change Interrupts (PCINT)
// ------------------------------

#define OUT1_PIN  3
#define OUT2_PIN  4
#define OUT3_PIN  5

volatile unsigned long out1P = 0;
volatile unsigned long out2P = 0;
volatile unsigned long out3P = 0;

volatile uint8_t lastState;

// Convert pulse count to L/min
float pulsesToLPM(unsigned long pulses) {
  return pulses / 7.5;  // Standard YF-S201 conversion
}

void setup() {
  Serial.begin(9600);

  pinMode(OUT1_PIN, INPUT);
  pinMode(OUT2_PIN, INPUT);
  pinMode(OUT3_PIN, INPUT);

  // Enable Pin Change Interrupts for PORTD (pins 0–7)
  PCICR  |= (1 << PCIE2);

  // Enable PCINT on pins 3,4,5
  PCMSK2 |= (1 << PCINT19);  // D3
  PCMSK2 |= (1 << PCINT20);  // D4
  PCMSK2 |= (1 << PCINT21);  // D5

  lastState = PIND;

  Serial.println("3-Channel Flow Monitoring Started...\n");
}

// ------------------------------------
// PCINT Interrupt (for pins 0–7)
// ------------------------------------
ISR(PCINT2_vect) {
  uint8_t current = PIND;

  // Rising edges
  if ((current & (1 << OUT1_PIN)) && !(lastState & (1 << OUT1_PIN)))
    out1P++;

  if ((current & (1 << OUT2_PIN)) && !(lastState & (1 << OUT2_PIN)))
    out2P++;

  if ((current & (1 << OUT3_PIN)) && !(lastState & (1 << OUT3_PIN)))
    out3P++;

  lastState = current;
}

// ------------------------------------
// Print values every 3 seconds
// ------------------------------------
void loop() {
  static unsigned long lastMillis = 0;

  if (millis() - lastMillis >= 3000) {
    lastMillis = millis();

    // Copy pulse counts safely
    noInterrupts();
    unsigned long pO1 = out1P; out1P = 0;
    unsigned long pO2 = out2P; out2P = 0;
    unsigned long pO3 = out3P; out3P = 0;
    interrupts();

    // Convert to L/min
    float fO1 = pulsesToLPM(pO1);
    float fO2 = pulsesToLPM(pO2);
    float fO3 = pulsesToLPM(pO3);

    // Print results
    Serial.print("Outlet 1 Flow  : "); Serial.print(fO1, 2); Serial.println(" L/min");
    Serial.print("Outlet 2 Flow  : "); Serial.print(fO2, 2); Serial.println(" L/min");
    Serial.print("Outlet 3 Flow  : "); Serial.print(fO3, 2); Serial.println(" L/min");
    Serial.println("------------------------------------");
  }
}
