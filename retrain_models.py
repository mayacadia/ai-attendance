"""
Automated retraining script for Prophet employee models.
Runs model_generator.py and logs retraining events.
"""
import subprocess
import datetime
import os

MODEL_GENERATOR = "model_generator.py"
LOG_FILE = "retrain_log.txt"

# Run the model generator script
result = subprocess.run(["C:/Python313/python.exe", MODEL_GENERATOR], capture_output=True, text=True)

# Log retraining event
with open(LOG_FILE, "a") as log:
    log.write(f"[{datetime.datetime.now()}] Retraining run\n")
    log.write(result.stdout)
    log.write(result.stderr)
    log.write("\n---\n")

print("Retraining complete. See retrain_log.txt for details.")
