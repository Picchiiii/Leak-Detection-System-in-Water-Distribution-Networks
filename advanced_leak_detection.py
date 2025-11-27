"""
=============================================================
 Advanced Leak Detection System
 Copyright © 2025 Picchiiii
=============================================================

This program reads flow values from Arduino through Serial,
calculates similarity (based on Coefficient of Variation),
detects leaks, identifies WHERE the leak occurs, saves data
into SQLite, and reports everything to Blynk Cloud.

Each part of the system has been documented clearly so that
anyone—even beginners—can understand the working.
"""

import serial
import time
import requests
import os
import sqlite3
from datetime import datetime
from collections import deque
from dotenv import load_dotenv

# -----------------------------------------------------------
# LOAD ENVIRONMENT VARIABLES
# -----------------------------------------------------------
load_dotenv()
BLYNK_AUTH = os.getenv("BLYNK_AUTH")

if not BLYNK_AUTH:
    raise ValueError("ERROR: BLYNK_AUTH not found in environment variables!")

# -----------------------------------------------------------
# CONFIGURATION PARAMETERS
# -----------------------------------------------------------
PORT = "COM8"         # Arduino port
BAUD = 9600           # Serial baud rate

# Blynk URLs
BLYNK_UPDATE = f"https://blynk.cloud/external/api/update?token={BLYNK_AUTH}"
BLYNK_NOTIFY = f"https://blynk.cloud/external/api/notify?token={BLYNK_AUTH}"

# Virtual pin mapping
LED_PIN       = 10
V_OUT1        = 1
V_OUT2        = 2
V_OUT3        = 3
V_LEAK        = 11
V_ALARM       = 12
V_CHART       = 13
V_SEVERITY    = 14
V_LOCATION    = 15
V_THRESHOLD   = 16

# Detection-related values
SIMILARITY_THRESHOLD = 95.0     # Initial threshold
MIN_FLOW = 14.0                 # Minimum flow to consider detection valid
BLINK_INTERVAL = 0.5            # LED blink interval (sec)

# Trend/learning memory buffers
similarity_history = deque(maxlen=200)   # Long-term learning
similarity_buffer = deque(maxlen=10)     # Short-term variation detection

# -----------------------------------------------------------
# SERIAL SETUP
# -----------------------------------------------------------
ser = serial.Serial(PORT, BAUD, timeout=1)
time.sleep(2)

# -----------------------------------------------------------
# SQLITE DATABASE SETUP
# -----------------------------------------------------------
conn = sqlite3.connect("data.db")
c = conn.cursor()

c.execute("""
    CREATE TABLE IF NOT EXISTS leak_data_1 (
        timestamp TEXT,
        out1 REAL,
        out2 REAL,
        out3 REAL,
        similarity REAL
    )
""")
conn.commit()

print("Advanced Leak Detection System Started")

# -----------------------------------------------------------
# VARIABLES
# -----------------------------------------------------------
out1 = out2 = out3 = 0.0
last_blynk_update = time.time()
last_blink_time = 0
blink_on = False
last_leak_state = None  # To avoid repeating notifications

# -----------------------------------------------------------
# HELPER FUNCTIONS
# -----------------------------------------------------------

def send_to_blynk(pin, value):
    """Send a value to a specific Blynk virtual pin."""
    try:
        requests.get(f"{BLYNK_UPDATE}&V{pin}={value}", timeout=4)
    except Exception as e:
        print(f"[ERROR] Blynk send failed: {e}")

def notify(message):
    """Send a push notification through Blynk."""
    try:
        requests.get(
            f"{BLYNK_NOTIFY}&message={requests.utils.requote_uri(message)}", 
            timeout=4
        )
        print(f"[NOTIFY] {message}")
    except Exception as e:
        print(f"[ERROR] Notification failed: {e}")

def trigger_event(event_code, message=""):
    """Trigger a Blynk event (for automation rules)."""
    try:
        url = (
            "https://blynk.cloud/external/api/logEvent"
            f"?token={BLYNK_AUTH}&code={event_code}"
        )
        if message:
            url += f"&description={requests.utils.requote_uri(message)}"

        response = requests.get(url, timeout=4)
        print(f"[EVENT] Triggered: {event_code} | {response.text}")
    except Exception as e:
        print(f"[ERROR] Event trigger failed: {e}")

def parse_line(line):
    """Parse incoming serial line formatted as: 'Outlet 1 Flow: 15.2 L/min'"""
    try:
        parts = line.split(":")
        name = parts[0].strip()
        value = float(parts[1].split("L/min")[0].strip())
        return name, value
    except:
        return None, None

def save_to_db(timestamp, out1, out2, out3, similarity):
    """Insert flow data into SQLite."""
    try:
        c.execute(
            'INSERT INTO leak_data_1 VALUES (?, ?, ?, ?, ?)',
            (timestamp, out1, out2, out3, similarity)
        )
        conn.commit()
    except Exception as e:
        print(f"[ERROR] DB insert failed: {e}")

def get_leak_severity(sim):
    """Categorize severity based on similarity %."""
    if sim < 70: return "CRITICAL"
    if sim < 80: return "SEVERE"
    if sim < 90: return "MODERATE"
    if sim < 95: return "MINOR"
    return "NONE"

def detect_leak_pair(o1, o2, o3):
    """
    Check which 2 outlets have the largest difference.
    Leak is likely between those two lines.
    """
    diffs = {
        "Between Outlet 1 & Outlet 2": abs(o1 - o2),
        "Between Outlet 1 & Outlet 3": abs(o1 - o3),
        "Between Outlet 2 & Outlet 3": abs(o2 - o3)
    }
    return max(diffs, key=diffs.get)

# -----------------------------------------------------------
# MAIN LOOP
# -----------------------------------------------------------
while True:
    try:
        # -------------------------------
        # READ SERIAL DATA
        # -------------------------------
        raw = ser.readline()
        if raw:
            line = raw.decode(errors='ignore').strip()
            if line:
                print("[SERIAL]", line)
                name, value = parse_line(line)

                # Assign values to the correct outlet
                if name == "Outlet 1 Flow": out1 = value
                elif name == "Outlet 2 Flow": out2 = value
                elif name == "Outlet 3 Flow": out3 = value

        # -------------------------------
        # CALCULATE SIMILARITY
        # -------------------------------
        values = [out1, out2, out3]

        if all(v > MIN_FLOW for v in values):
            # Coefficient of Variation method
            mean_val = sum(values) / 3
            variance = sum((x - mean_val) ** 2 for x in values) / 3
            std_dev = variance ** 0.5
            similarity = (1 - (std_dev / mean_val)) * 100
        else:
            similarity = 100.0  # When flow is too low, assume stable

        similarity_buffer.append(similarity)

        # -------------------------------
        # TIME-SERIES DROP DETECTION
        # -------------------------------
        sudden_drop_leak = False
        if len(similarity_buffer) == 10:
            avg_sim = sum(similarity_buffer) / len(similarity_buffer)
            if similarity < avg_sim * 0.90:
                sudden_drop_leak = True

        # -------------------------------
        # ADAPTIVE THRESHOLD LEARNING
        # -------------------------------
        if similarity > SIMILARITY_THRESHOLD:
            similarity_history.append(similarity)

        if len(similarity_history) > 50:
            learned_avg = sum(similarity_history) / len(similarity_history)
            SIMILARITY_THRESHOLD = learned_avg * 0.97
            send_to_blynk(V_THRESHOLD, round(SIMILARITY_THRESHOLD, 2))

        # Final leak decision
        is_leak = (similarity < SIMILARITY_THRESHOLD) or sudden_drop_leak

        # Save reading to database
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_to_db(timestamp, out1, out2, out3, similarity)

        # Send similarity to chart
        send_to_blynk(V_CHART, similarity)

        # ---------------------------------------------------
        # HANDLE LEAK
        # ---------------------------------------------------
        if is_leak:

            severity  = get_leak_severity(similarity)
            location  = detect_leak_pair(out1, out2, out3)

            # Prevent repeated notifications
            if last_leak_state != True:
                notify(f"Leak Detected! Severity: {severity}, {location}")
                trigger_event("leak_detected", f"{severity} leak {location}. Sim={similarity:.1f}%")
                last_leak_state = True

            # Blink LED
            if time.time() - last_blink_time >= BLINK_INTERVAL:
                blink_on = not blink_on
                send_to_blynk(LED_PIN, 255 if blink_on else 0)
                last_blink_time = time.time()

            # Update dashboard
            send_to_blynk(V_LEAK, f"Leak! {similarity:.1f}%")
            send_to_blynk(V_SEVERITY, severity)
            send_to_blynk(V_LOCATION, location)
            send_to_blynk(V_ALARM, 255)

        else:
            # No leak → reset visuals
            send_to_blynk(LED_PIN, 0)
            send_to_blynk(V_LEAK, f"OK ({similarity:.1f}%)")
            send_to_blynk(V_SEVERITY, "NONE")
            send_to_blynk(V_LOCATION, "-")
            send_to_blynk(V_ALARM, 0)
            last_leak_state = False

        # ---------------------------------------------------
        # SEND FLOW VALUES TO BLYNK EVERY 5 SECONDS
        # ---------------------------------------------------
        if time.time() - last_blynk_update >= 5:
            send_to_blynk(V_OUT1, out1)
            send_to_blynk(V_OUT2, out2)
            send_to_blynk(V_OUT3, out3)
            last_blynk_update = time.time()

    except Exception as e:
        print(f"[ERROR] Main loop: {e}")

    time.sleep(0.05)
