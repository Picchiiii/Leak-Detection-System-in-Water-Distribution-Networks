// --- PIN ASSIGNMENT ---
const byte sensorPin1 = 2;   // Sensor 1
const byte sensorPin2 = 3;   // Sensor 2
const byte sensorPin3 = 8;   // Sensor 3 (polled)

// Pulse counters
volatile unsigned long pulseCount1 = 0;
volatile unsigned long pulseCount2 = 0;
unsigned long pulseCount3 = 0;  // No interrupt here

// Calibration factor for flow sensors
float calibrationFactor = 7.5;   // Pulses per second at 1 L/min

unsigned long oldTime = 0;
int lastState3 = HIGH;

// Interrupt functions (NO IRAM_ATTR)
void pulseCounter1() { pulseCount1++; }
void pulseCounter2() { pulseCount2++; }

void setup() {
  Serial.begin(9600);

  pinMode(sensorPin1, INPUT_PULLUP);

  pinMode(sensorPin2, INPUT_PULLUP);
  pinMode(sensorPin3, INPUT_PULLUP);

  // Attach interrupts (valid only on pins 2 and 3)
  attachInterrupt(digitalPinToInterrupt(sensorPin1), pulseCounter1, RISING);
  attachInterrupt(digitalPinToInterrupt(sensorPin2), pulseCounter2, RISING);

  Serial.println("Flow Sensors Started...");
}

void loop() {

  // --- POLLING for SENSOR 3 (Pin 5) ---
  int currState3 = digitalRead(sensorPin3);
  if (currState3 == HIGH && lastState3 == LOW) {
    pulseCount3++;  // rising edge detected
  }
  lastState3 = currState3;

  // --- Every 2 seconds ---
  if (millis() - oldTime >= 2000) {
    oldTime = millis();

    // Copy interrupt data safely
    noInterrupts();
    unsigned long pulses1 = pulseCount1;
    unsigned long pulses2 = pulseCount2;
    pulseCount1 = 0;
    pulseCount2 = 0;
    interrupts();

    unsigned long pulses3 = pulseCount3;
    pulseCount3 = 0;

    // Convert pulses to L/min
    float flowRate1 = (pulses1 / 2.0) / calibrationFactor;
    float flowRate2 = (pulses2 / 2.0) / calibrationFactor;
    float flowRate3 = (pulses3 / 2.0) / calibrationFactor;

    // ---- COLUMN OUTPUT ----
    Serial.println("------------------------------");
    Serial.print("Sensor 1 (Pin 3):   ");
    Serial.print(flowRate1);
    Serial.println(" L/min");

    Serial.print("Sensor 2 (Pin 4):   ");
    Serial.print(flowRate2);
    Serial.println(" L/min");

    // Serial.print("Sensor 3 (Pin 5):   ");
    // Serial.print(flowRate3);
    // Serial.println(" L/min");
    Serial.println("------------------------------");
  }
}
