import pandas as pd
import numpy as np
from datetime import datetime
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

# === Load and preprocess ===
df = pd.read_excel("attendance.xlsx")
df.columns = df.columns.str.strip()  # Remove any invisible characters or trailing spaces

# Convert 'Date' to datetime
df['Date'] = pd.to_datetime(df['Date'], errors='coerce')

# Convert 'First In' and 'Last Out' to datetime and extract time
df['First In'] = pd.to_datetime(df['First In'].astype(str), errors='coerce').dt.time
df['Last Out'] = pd.to_datetime(df['Last Out'].astype(str), errors='coerce').dt.time

# Handle missing values
df.dropna(subset=['Date', 'First In', 'Last Out'], inplace=True)  # Drop rows with missing essential data

# Function to convert time to minutes
def time_to_minutes(t):
    if pd.isnull(t):
        return np.nan
    return t.hour * 60 + t.minute

# Create 'InMins' and 'OutMins' columns
df['InMins'] = df['First In'].apply(time_to_minutes)
df['OutMins'] = df['Last Out'].apply(time_to_minutes)

# Remove rows with missing time info
clean_df = df.dropna(subset=['InMins', 'OutMins']).copy()

# === Feature Engineering ===
# Create additional features
clean_df['Shift Duration'] = clean_df['OutMins'] - clean_df['InMins']  # Duration of the shift in minutes
clean_df['Day of Week'] = clean_df['Date'].dt.day_name()  # Day of the week

# === Outlier Detection ===
# Remove outliers based on shift duration (e.g., negative durations or excessively long shifts)
clean_df = clean_df[(clean_df['Shift Duration'] >= 0) & (clean_df['Shift Duration'] <= 1440)]

# === DBSCAN Clustering with cyclical features ===
def encode_cyclical(mins):
    radians = 2 * np.pi * mins / 1440
    return np.sin(radians), np.cos(radians)

in_sin, in_cos = encode_cyclical(clean_df['InMins'])
out_sin, out_cos = encode_cyclical(clean_df['OutMins'])

X = np.column_stack((in_sin, in_cos, out_sin, out_cos))
X_scaled = StandardScaler().fit_transform(X)  # Scale features for better clustering

# Use silhouette score to find optimal eps
best_eps = 0.3  # Placeholder, you can implement a loop to find the best value
dbscan = DBSCAN(eps=best_eps, min_samples=10, metric='euclidean')
clean_df['ShiftCluster'] = dbscan.fit_predict(X_scaled)

# Label shift types based on InMins
def label_shift(row):
    if row['InMins'] >= 1140 or row['InMins'] <= 300:
        return 'Night'
    elif 300 < row['InMins'] < 1020:
        return 'Day'
    else:
        return 'Other'

clean_df['ShiftType'] = clean_df.apply(label_shift, axis=1)

# === Overtime Detection ===
def is_overtime(row):
    return 1080 <= row['OutMins'] <= 1230  # between 6:00 PM and 8:30 PM

clean_df['Overtime'] = clean_df.apply(is_overtime, axis=1)

# === Shift Switch Detection ===
remarks = []

for emp_id, group in clean_df.groupby('Employee ID'):
    group = group.sort_values('Date').reset_index(drop=True)
    prev_shift = None
    for idx, row in group.iterrows():
        shift = row['ShiftType']
        # Log shift switch if the shift type changes
        if prev_shift is not None and shift != prev_shift:
            remarks.append((row['Date'], emp_id, f"Shift switch: {prev_shift} → {shift}"))
        else:
            # If no shift switch, log "Nothing remarkable"
            remarks.append((row['Date'], emp_id, "Nothing remarkable"))
        prev_shift = shift  # Update previous shift to current shift

# Create DataFrame for remarks
remark_df = pd.DataFrame(remarks, columns=['Date', 'Employee ID', 'Remark'])
# Remove duplicates, keeping the last remark for each date and employee
remark_df = remark_df.drop_duplicates(subset=['Date', 'Employee ID'], keep='last')
# Merge remarks back into clean_df
clean_df = pd.merge(clean_df, remark_df, on=['Date', 'Employee ID'], how='left')

# === Anomaly Detection using Isolation Forest ===
iso_forest = IsolationForest(contamination=0.05, random_state=42)
clean_df['Anomaly'] = iso_forest.fit_predict(X_scaled)
clean_df['AnomalyFlag'] = clean_df['Anomaly'].apply(lambda x: 'Anomalous' if x == -1 else 'Normal')

# === Merge with original ===
final_df = pd.merge(df, clean_df[['Date', 'Employee ID', 'ShiftType', 'Overtime', 'Remark', 'AnomalyFlag']], 
                    on=['Date', 'Employee ID'], how='left')

# === Export ===
final_df.to_excel("attendance_with_patterns.xlsx", index=False)
print("✅ attendance_with_patterns.xlsx generated with DBSCAN clustering, overtime, shift switch, and anomaly detection.")
