import pandas as pd
import numpy as np
import os
from datetime import datetime
from scipy.spatial.distance import mahalanobis
from numpy.linalg import inv
from sklearn.covariance import MinCovDet
from prophet import Prophet
import joblib
import warnings
warnings.filterwarnings("ignore")

# === Load Data ===
df = pd.read_excel("attendance.xlsx")

# === Clean & Convert ===
df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
df['TimeIn'] = pd.to_datetime(df['TimeIn'], format='%H:%M:%S', errors='coerce').dt.time
df['TimeOut'] = pd.to_datetime(df['TimeOut'], format='%H:%M:%S', errors='coerce').dt.time

# Drop rows with missing values
df.dropna(subset=['Date', 'TimeIn', 'TimeOut'], inplace=True)

# Add derived columns
df['TimeInMins'] = df['TimeIn'].apply(lambda x: x.hour * 60 + x.minute)
df['TimeOutMins'] = df['TimeOut'].apply(lambda x: x.hour * 60 + x.minute)
df['DayOfWeek'] = df['Date'].dt.dayofweek

# === Directory to Save Prophet Models ===
MODEL_DIR = "prophet_models"
os.makedirs(MODEL_DIR, exist_ok=True)

# === Forecast Function with Joblib Caching ===
def forecast_timein(group, emp_id):
    prophet_df = group[['Date', 'TimeInMins']].rename(columns={'Date': 'ds', 'TimeInMins': 'y'})
    if len(prophet_df) < 10:
        return None
    
    model_path = os.path.join(MODEL_DIR, f"prophet_emp_{emp_id}.joblib")
    
    if os.path.exists(model_path):
        model = joblib.load(model_path)
    else:
        model = Prophet(daily_seasonality=True)
        model.fit(prophet_df)
        joblib.dump(model, model_path)

    future = model.make_future_dataframe(periods=0)
    forecast = model.predict(future)
    
    merged = pd.merge(group, forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']], left_on='Date', right_on='ds', how='left')
    return merged

# === Main Analysis Function ===
def analyze_employee(group, emp_id):
    group = group.dropna(subset=['TimeInMins', 'TimeOutMins', 'DayOfWeek'])

    if len(group) < 5:
        group['FinalStatus'] = 'Insufficient Data'
        return group

    # Mahalanobis distance
    X = group[['TimeInMins', 'TimeOutMins', 'DayOfWeek']].values
    robust_cov = MinCovDet().fit(X)
    center = robust_cov.location_
    cov_inv = inv(robust_cov.covariance_)
    group['MahalanobisDist'] = [mahalanobis(x, center, cov_inv) for x in X]
    threshold = np.percentile(group['MahalanobisDist'], 95)
    group['MahaFlag'] = group['MahalanobisDist'] > threshold

    # Rolling means and stds
    group = group.sort_values('Date')
    group['RollingMeanIn'] = group['TimeInMins'].rolling(10, min_periods=5).mean()
    group['RollingStdIn'] = group['TimeInMins'].rolling(10, min_periods=5).std()
    group['RollingMeanOut'] = group['TimeOutMins'].rolling(10, min_periods=5).mean()
    group['RollingStdOut'] = group['TimeOutMins'].rolling(10, min_periods=5).std()

    group['Late'] = group['TimeInMins'] > (group['RollingMeanIn'] + group['RollingStdIn'] * 1.5)
    group['Overtime'] = group['TimeOutMins'] > (group['RollingMeanOut'] + group['RollingStdOut'] * 1.5)

    # Prophet Forecast
    forecasted = forecast_timein(group, emp_id)
    if forecasted is not None:
        group = forecasted
        group['ForecastFlag'] = (group['TimeInMins'] < group['yhat_lower']) | (group['TimeInMins'] > group['yhat_upper'])
    else:
        group['ForecastFlag'] = False

    # Final Classification
    def final_flag(row):
        if row['Late']:
            return 'Late'
        elif row['Overtime']:
            return 'Overtime'
        elif row['MahaFlag'] or row['ForecastFlag']:
            return 'Anomalous'
        return 'Normal'

    group['FinalStatus'] = group.apply(final_flag, axis=1)
    return group

# === Run Analysis on All Employees ===
if 'EmployeeID' not in df.columns:
    df['EmployeeID'] = 999

final_results = []
for emp_id, group in df.groupby('EmployeeID'):
    analyzed = analyze_employee(group.copy(), emp_id)
    final_results.append(analyzed)

# === Save Output ===
final_df = pd.concat(final_results, ignore_index=True)
final_df.to_excel("analyzed_attendance_output.xlsx", index=False)
print("✅ Analysis complete. Output saved to analyzed_attendance_output.xlsx")
