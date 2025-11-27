# ---------------------------------------------------------------------------
#  ADVANCED LEAK DETECTION SYSTEM (Python → Arduino → Blynk)
#
#  Features:
#   - Reads 3 flow sensor values via serial from Arduino
#   - Calculates flow similarity using CV (Coefficient of Variation)
#   - Detects leaks when similarity drops below a threshold
#   - Finds leak location by comparing outlet differences
#   - Stores data into SQLite database
#   - Sends updates, notifications, and events to Blynk Cloud
#   - LED blinking alarm + real-time chart updates
#
#  © Picchiiii – All Rights Reserved
# ---------------------------------------------------------------------------

import serial
import time
import requests
import os
import sqlite3
from datetime import datetime
from dotenv import load_dotenv
from urllib.parse import quote_plus

# ------------------------
# LOAD ENVIRONMENT VARIABLES
# ------------------------
load_dotenv()
BLYNK_AUTH = os.getenv("BLYNK_AUTH")
if not BLYNK_AUTH:
    raise ValueError("ERROR: BLYNK_AUTH not found in environment variables!")

# ------------------------
# CONFIGURATION
# ------------------------
PORT = "COM8"          # Arduino COM port
BAUD = 9600            # Serial speed

# Blynk API URLs
BLYNK_UPDATE = f"https://blynk.cloud/external/api/update?token={BLYNK_AUTH}"
BLYNK_NOTIFY = f"https://blynk.cloud/external/api/notify?token={BLYNK_AUTH}"

# Virtual pins
LED_PIN   = 10  # Status LED on Blynk dashboard
V_OUT1    = 1   # Outlet 1 flow
V_OUT2    = 2   # Outlet 2 flow
V_OUT3    = 3   # Outlet 3 flow
V_LEAK    = 11  # Leak status text
V_ALARM   = 12  # Alarm (0/255)
V_CHART   = 13  # Similarity chart

# Thresholds
SIMILARITY_THRESHOLD = 95.0   # CV similarity minimum for stable condition
MIN_FLOW = 14.0               # Minimum valid flow before detection begins
BLINK_INTERVAL = 0.5          # LED blink speed during leak

# ------------------------
# SERIAL CONNECTION
# ------------------------
ser = serial.Serial(PORT, BAUD, timeout=1)
time.sleep(2)  # Allow Arduino to reset

# ------------------------
# DATABASE SETUP (SQLite)
# ------------------------
conn = sqlite3.connect("data.db")
c = conn.cursor()

c.execute('''
    CREATE TABLE IF NOT EXISTS leak_data_2 (
        timestamp TEXT,
        out1 REAL,
        out2 REAL,
        out3 REAL,
        similarity REAL
    )
''')
conn.commit()

print("Started Python -> Arduino -> Blynk (CV Leak Detection Mode)")

# ------------------------
# VARIABLES
# ------------------------
out1 = out2 = out3 = 0.0
last_blynk_update = time.time()
last_blink_time = 0
blink_on = False
last_leak_state = None  # Tracks transitions from OK → Leak or Leak → OK


# ------------------------
# FUNCTIONS
# ------------------------

# Send data to Blynk virtual pin
def send_to_blynk(pin, value):
    try:
        requests.get(f"{BLYNK_UPDATE}&V{pin}={value}", timeout=4)
    except Exception as e:
        print(f"[ERROR] Blynk send failed: {e}")

# Send notification popup to Blynk app
def notify(message):
    try:
        requests.get(f"{BLYNK_NOTIFY}&message={requests.utils.requote_uri(message)}", timeout=4)
        print(f"[BLYNK] Notification sent: {message}")
    except Exception as e:
        print(f"[ERROR] Blynk notify failed: {e}")

# Trigger event in Blynk (for event logging)
def trigger_event(event_code, message=""):
    try:
        url = (
            f"https://blynk.cloud/external/api/logEvent"
            f"?token={BLYNK_AUTH}"
            f"&code={event_code}"
        )

        # Description MUST BE URL safe → fixed using quote_plus
        if message:
            url += f"&description={quote_plus(message)}"

        response = requests.get(url, timeout=4)
        print(f"[BLYNK] Event Triggered: {event_code} | {response.text}")

    except Exception as e:
        print(f"[ERROR] Event trigger failed: {e}")

# Converts serial text like "Outlet 1 Flow: 15.2 L/min" → (name, value)
def parse_line(line):
    try:
        parts = line.split(":")
        name = parts[0].strip()
        value = float(parts[1].split("L/min")[0].strip())
        return name, value
    except:
        return None, None

# Save flow + similarity to database
def save_to_db(timestamp, out1, out2, out3, similarity):
    try:
        c.execute('INSERT INTO leak_data_2 VALUES (?, ?, ?, ?, ?)',
                  (timestamp, out1, out2, out3, similarity))
        conn.commit()
    except Exception as e:
        print(f"[ERROR] DB insert failed: {e}")


# ------------------------
# INITIAL BLYNK STATE
# ------------------------
send_to_blynk(LED_PIN, 0)
send_to_blynk(V_LEAK, "System Stable")
send_to_blynk(V_ALARM, 0)
send_to_blynk(V_CHART, 0)


# ---------------------------------------------------------------------------
#                             MAIN LOOP
# ---------------------------------------------------------------------------
while True:
    try:
        # Read incoming serial line from Arduino
        raw = ser.readline()
        if raw:
            line = raw.decode(errors='ignore').strip()

            # Only process valid flow lines
            if line:
                name, value = parse_line(line)
                if name and value is not None:
                    print("[SERIAL]", line)

                    # Map outlet flows
                    if name == "Outlet 1 Flow": out1 = value
                    elif name == "Outlet 2 Flow": out2 = value
                    elif name == "Outlet 3 Flow": out3 = value

        # Collect flows
        values = [out1, out2, out3]

        # -------------------------------------------------------
        # CV-BASED LEAK DETECTION (Coefficient of Variation)
        # -------------------------------------------------------
        if all(v > MIN_FLOW for v in values):

            mean_val = sum(values) / 3

            if mean_val > 0:
                variance = sum((x - mean_val) ** 2 for x in values) / 3
                std_dev = variance ** 0.5
                cv = std_dev / mean_val
                similarity = (1 - cv) * 100  # Convert to similarity %
            else:
                similarity = 100.0

            # Leak detected if similarity drops too low
            is_leak = similarity < SIMILARITY_THRESHOLD

        else:
            # If flows are too low, assume stable
            similarity = 100.0
            is_leak = False

        # Save data to DB
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_to_db(timestamp, out1, out2, out3, similarity)

        # Send similarity to Blynk chart
        send_to_blynk(V_CHART, similarity)


        # -------------------------------------------------------
        # LEAK LOCATION FINDER (BIGGEST FLOW DIFFERENCE WINS)
        # -------------------------------------------------------
        def find_leak_location(o1, o2, o3):
            diffs = {
                "Outlet 1 & Outlet 2": abs(o1 - o2),
                "Outlet 1 & Outlet 3": abs(o1 - o3),
                "Outlet 2 & Outlet 3": abs(o2 - o3),
            }
            return max(diffs, key=diffs.get)

        leak_location = find_leak_location(out1, out2, out3)


        # -------------------------------------------------------
        # LEAK HANDLING & BLYNK OUTPUT
        # -------------------------------------------------------
        if is_leak:

            # Leak JUST occurred (transition from OK → Leak)
            if last_leak_state != True:

                msg = f"Leak Detected! ({similarity:.1f}% similarity). Likely between {leak_location}"

                notify(msg)
                trigger_event("leak_detected", msg)

                last_leak_state = True

            # Blink alarm LED
            if time.time() - last_blink_time >= BLINK_INTERVAL:
                blink_on = not blink_on
                send_to_blynk(LED_PIN, 255 if blink_on else 0)
                last_blink_time = time.time()

            send_to_blynk(V_LEAK, f"LEAK: {leak_location} | {similarity:.1f}%")
            send_to_blynk(V_ALARM, 255)

        else:
            # Leak JUST stopped (transition from Leak → OK)
            if last_leak_state != False:
                send_to_blynk(LED_PIN, 0)
                last_leak_state = False

            send_to_blynk(V_LEAK, f"OK ({similarity:.1f}%)")
            send_to_blynk(V_ALARM, 0)


        # -------------------------------------------------------
        # UPDATE FLOW VALUES TO BLYNK EVERY 6 SECONDS
        # -------------------------------------------------------
        if time.time() - last_blynk_update >= 6:

            send_to_blynk(V_OUT1, out1)
            send_to_blynk(V_OUT2, out2)
            send_to_blynk(V_OUT3, out3)

            last_blynk_update = time.time()
            print("[INFO] Blynk data updated\n")

    except Exception as e:
        print(f"[ERROR] Main loop: {e}")

    time.sleep(0.05)  # Prevent CPU overload
