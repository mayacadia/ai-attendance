
# Improved Prophet model generator

import pandas as pd
from prophet import Prophet
import joblib
import os
import matplotlib.pyplot as plt

# Config
ATTENDANCE_FILE = "attendance.xlsx"
MODEL_DIR = "employee_models"
PLOT_DIR = "model_plots"
MIN_DATA_POINTS = 5

# Load attendance data
try:
    df = pd.read_excel(ATTENDANCE_FILE)
except Exception as e:
    print(f"❌ Error loading {ATTENDANCE_FILE}: {e}")
    exit(1)

# Ensure required columns
required_cols = ["Date", "Employee ID", "First In"]
if not all(col in df.columns for col in required_cols):
    print(f"❌ Required columns missing in attendance file. Found columns: {df.columns.tolist()}")
    exit(1)

# Ensure date column is datetime
df["Date"] = pd.to_datetime(df["Date"], errors="coerce")

# Create directories for models and plots if not exists
os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(PLOT_DIR, exist_ok=True)

models_saved = 0
skipped = 0

def tune_and_fit_prophet(df):
    # Try different hyperparameters and select the best by cross-validation
    best_model = None
    best_mape = float('inf')
    best_params = None
    param_grid = [
        {"seasonality_mode": "additive", "changepoint_prior_scale": 0.05},
        {"seasonality_mode": "multiplicative", "changepoint_prior_scale": 0.5},
        {"seasonality_mode": "additive", "changepoint_prior_scale": 0.5},
        {"seasonality_mode": "multiplicative", "changepoint_prior_scale": 0.05},
    ]
    # Use last 20% for validation if enough data
    if len(df) < 10:
        train_df = df
        val_df = None
    else:
        split = int(len(df) * 0.8)
        train_df = df.iloc[:split]
        val_df = df.iloc[split:]
    for params in param_grid:
        try:
            model = Prophet(seasonality_mode=params["seasonality_mode"], changepoint_prior_scale=params["changepoint_prior_scale"])
            model.fit(train_df)
            if val_df is not None:
                future = val_df[["ds"]]
                forecast = model.predict(future)
                y_true = val_df["y"].values
                y_pred = forecast["yhat"].values
                mape = (abs(y_true - y_pred) / (y_true + 1e-6)).mean()
            else:
                mape = 0
            if mape < best_mape:
                best_mape = mape
                best_model = model
                best_params = params
        except Exception as e:
            continue
    return best_model, best_params, best_mape

for emp_id, emp_df in df.groupby("Employee ID"):
    emp_df = emp_df.copy()
    emp_df["First In"] = pd.to_datetime(emp_df["First In"], format="%H:%M:%S", errors="coerce")
    emp_df["minutes_from_midnight"] = (
        emp_df["First In"].dt.hour * 60 + emp_df["First In"].dt.minute
    )
    prophet_df = emp_df[["Date", "minutes_from_midnight"]].rename(
        columns={"Date": "ds", "minutes_from_midnight": "y"}
    ).dropna()

    if len(prophet_df) < MIN_DATA_POINTS:
        print(f"⏭️ Skipping Employee {emp_id}: not enough data ({len(prophet_df)} rows)")
        skipped += 1
        continue

    try:
        model, params, mape = tune_and_fit_prophet(prophet_df)
        if model is None:
            print(f"❌ Could not fit model for Employee {emp_id}")
            skipped += 1
            continue
        model_path = os.path.join(MODEL_DIR, f"prophet_employee_{emp_id}.pkl")
        joblib.dump(model, model_path)
        print(f"✅ Saved model for Employee {emp_id} to {model_path} | Best params: {params} | MAPE: {mape:.2f}")
        models_saved += 1

        # Visualization: Forecast next 30 days
        future = model.make_future_dataframe(periods=30)
        forecast = model.predict(future)
        fig = model.plot(forecast)
        plt.title(f"Employee {emp_id} Attendance Forecast")
        plt.xlabel("Date")
        plt.ylabel("Minutes from Midnight")
        plot_path = os.path.join(PLOT_DIR, f"forecast_{emp_id}.png")
        fig.savefig(plot_path)
        plt.close(fig)
    except Exception as e:
        print(f"❌ Error fitting/saving/plotting model for Employee {emp_id}: {e}")
        skipped += 1

print(f"\n🎉 Done! {models_saved} models saved, {skipped} employees skipped. Forecast plots saved in '{PLOT_DIR}'.")
