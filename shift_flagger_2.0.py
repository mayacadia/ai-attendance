# shift_flagger_company.py
import pandas as pd
import numpy as np
from prophet import Prophet
from datetime import datetime, timedelta, time
from pathlib import Path
import joblib

# ========== CONFIG ==========
INPUT_FILE = "attendance.xlsx"          # your file (xlsx)
MODEL_FILE = "company_prophet.pkl"      # saved Prophet model
ROLLING_DAYS = 90                       # retrain on last N days (if enough points)
THRESHOLD_HOURS = 1.0                   # deviation > this (hours) => anomaly
CONFIRM_DAYS = 5                        # consecutive days to accept permanent change
MIN_TRAIN_POINTS = 30                   # don't train unless at least this many rows
OUT_FLAGS = "shift_flags.xlsx"
OUT_CHANGES = "shift_changes.xlsx"
# Shift cluster centers (hours)
SHIFT_CLUSTERS = {
    "Morning": 8.0,
    "Mid": 14.0,
    "Graveyard": 22.0
}
# Shift assignment ranges (graveyard wraps)
SHIFT_RANGES = {
    "Morning": (4.0, 11.99),
    "Mid": (12.0, 15.99),
    # Graveyard = else (16:00 - 3:59)
}
# ============================

def parse_time_field(val):
    """Return datetime.time or None for missing/invalid inputs."""
    if pd.isna(val):
        return None
    if isinstance(val, time):
        return val
    try:
        ts = pd.to_datetime(val, errors='coerce')
        if pd.isna(ts):
            return None
        return ts.time()
    except Exception:
        return None

def hours_from_time(t):
    """Convert datetime.time to fractional hours 0-24 or np.nan."""
    if t is None:
        return np.nan
    return t.hour + t.minute/60.0 + t.second/3600.0

def assign_cluster_by_hour(hour):
    """Map an hour (0-24) to a cluster name, handling graveyard wrap-around."""
    if pd.isna(hour):
        return None
    # Assign to nearest cluster center (robust to small variations)
    return min(SHIFT_CLUSTERS.keys(), key=lambda k: abs(hour - SHIFT_CLUSTERS[k]))

def hours_diff(h1, h2):
    """Smallest absolute difference in hours considering wrap-around at 24."""
    if pd.isna(h1) or pd.isna(h2):
        return np.nan
    d = abs(h1 - h2)
    return min(d, 24 - d)

def load_and_prepare(path=INPUT_FILE):
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} not found")
    df = pd.read_excel(path, engine="openpyxl")
    # required columns
    expected = ["Employee ID", "Employee Name", "Rate", "Department", "Address", "Date", "First In", "Last Out"]
    missing = [c for c in expected if c not in df.columns]
    if missing:
        raise ValueError(f"Input file missing expected columns: {missing}")

    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.normalize()
    df["FirstInTime"] = df["First In"].apply(parse_time_field)
    df["FirstInHours"] = df["FirstInTime"].apply(hours_from_time)
    df["Cluster"] = df["FirstInHours"].apply(assign_cluster_by_hour)

    # prepare Prophet training table (ds, y = hours)
    prophet_df = df[["Date", "FirstInHours", "Cluster"]].rename(columns={"Date": "ds", "FirstInHours": "y"})
    prophet_df = prophet_df.dropna(subset=["ds", "y"]).reset_index(drop=True)

    return df, prophet_df

def train_prophet_model(prophet_df):
    """Train Prophet on the given prophet_df (must include ds,y)."""
    m = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=False)
    # Fit
    m.fit(prophet_df[["ds", "y"]])
    return m

def load_or_train_model(prophet_df, model_file=MODEL_FILE):
    """Load saved model if present; otherwise train new model and save it."""
    model_path = Path(model_file)
    if model_path.exists():
        print(f"Loading model from {model_file} ...")
        model = joblib.load(model_file)
    else:
        if len(prophet_df) < MIN_TRAIN_POINTS:
            raise ValueError(f"Not enough data to train model ({len(prophet_df)} rows). Need at least {MIN_TRAIN_POINTS}.")
        print("Training new Prophet model on full history...")
        model = train_prophet_model(prophet_df)
        joblib.dump(model, model_file)
        print(f"Saved model to {model_file}")
    return model

def rolling_retrain_if_needed(prophet_df, model, model_file=MODEL_FILE):
    """Retrain model on the last ROLLING_DAYS days if there are enough recent points."""
    latest = prophet_df["ds"].max()
    cutoff = latest - timedelta(days=ROLLING_DAYS)
    recent = prophet_df[prophet_df["ds"] >= cutoff].copy()
    if len(recent) >= MIN_TRAIN_POINTS:
        print(f"Retraining model on last {ROLLING_DAYS} days ({len(recent)} rows) to recalibrate...")
        model = train_prophet_model(recent)
        joblib.dump(model, model_file)
        print(f"Retrained and saved model to {model_file}")
    else:
        print(f"Not enough recent rows ({len(recent)}) for rolling retrain; skipping retrain.")
    return model

def predict_and_flag(df, prophet_df, model):
    # Build future set = all unique dates present
    future = prophet_df[["ds"]].drop_duplicates().sort_values("ds").reset_index(drop=True)
    forecast = model.predict(future)
    preds = forecast[["ds", "yhat"]].rename(columns={"yhat": "PredHours"})
    # Merge predictions back to rows by date
    df_out = df.merge(preds, left_on="Date", right_on="ds", how="left")
    df_out["PredCluster"] = df_out["PredHours"].apply(lambda h: assign_cluster_by_hour(h) if not pd.isna(h) else None)
    df_out["DeviationHours"] = df_out.apply(lambda r: hours_diff(r["FirstInHours"], r["PredHours"]) if not pd.isna(r["PredHours"]) else np.nan, axis=1)

    # Dynamic threshold: max(THRESHOLD_HOURS, 2 * std) per employee
    std = df["FirstInHours"].std(skipna=True)
    dynamic_threshold = max(THRESHOLD_HOURS, 2 * std) if not np.isnan(std) else THRESHOLD_HOURS
    df_out["AnomalyFlag"] = df_out["DeviationHours"] > dynamic_threshold
    # Fill NaNs for permanent change column
    df_out["PermanentChange"] = False

    # Additional anomaly detection: abrupt or alternating shift changes
    # Calculate difference in FirstInHours between consecutive days
    df_out = df_out.sort_values("Date").reset_index(drop=True)
    abrupt_threshold = 2.0  # Stricter: flag changes >2 hours
    df_out["ShiftDiff"] = df_out["FirstInHours"].diff().abs()
    df_out["AbruptChange"] = df_out["ShiftDiff"] > abrupt_threshold

    # Stricter: flag if alternating pattern occurs for 2+ consecutive days
    df_out["Alternating"] = False
    if len(df_out) >= 3:
        for i in range(2, len(df_out)):
            if (
                df_out.loc[i, "ShiftDiff"] > abrupt_threshold and
                df_out.loc[i-1, "ShiftDiff"] > abrupt_threshold and
                (df_out.loc[i, "FirstInHours"] == df_out.loc[i-2, "FirstInHours"])
            ):
                df_out.loc[i, "Alternating"] = True

    # Combine anomaly flags
    df_out["AnomalyFlag"] = df_out["AnomalyFlag"] | df_out["AbruptChange"] | df_out["Alternating"]
    return df_out

def detect_permanent_changes(flagged_df):
    """Detect confirmed permanent cluster changes per employee and clear anomaly flags for those runs."""
    flagged_df = flagged_df.sort_values(["Employee ID", "Date"]).reset_index(drop=True)
    changes = []
    # iterate per employee
    for emp, g in flagged_df.groupby("Employee ID"):
        g = g.sort_values("Date").reset_index(drop=True)
        n = len(g)
        i = 0
        while i < n:
            # Only consider a permanent change if the new pattern persists for CONFIRM_DAYS
            if pd.isna(g.loc[i, "Cluster"]) or pd.isna(g.loc[i, "PredCluster"]) or g.loc[i, "Cluster"] == g.loc[i, "PredCluster"]:
                i += 1
                continue
            new_cluster = g.loc[i, "Cluster"]
            # Check if the mismatch persists for CONFIRM_DAYS
            j = i
            while j < n and g.loc[j, "Cluster"] == new_cluster and g.loc[j, "Cluster"] != g.loc[j, "PredCluster"]:
                j += 1
            run_len = j - i
            # Only flag as permanent if the new pattern is sustained and not just a single outlier
            if run_len >= CONFIRM_DAYS:
                # Check that after the run, the new pattern continues (not just a short burst)
                sustained = True
                if j < n:
                    # If after the run, the observed cluster reverts, don't flag as permanent
                    if g.loc[j, "Cluster"] != new_cluster:
                        sustained = False
                if sustained:
                    for k in range(i, j):
                        row_index = g.index[k]
                        flagged_df.at[row_index, "PermanentChange"] = True
                        flagged_df.at[row_index, "AnomalyFlag"] = False
                    changes.append({
                        "Employee ID": emp,
                        "Employee Name": g.loc[i, "Employee Name"],
                        "FromDate": g.loc[i, "Date"].date(),
                        "ToDate": g.loc[j-1, "Date"].date(),
                        "NewCluster": new_cluster,
                        "RunLengthDays": run_len
                    })
                    i = j
                else:
                    i += 1
            else:
                i += 1
    changes_df = pd.DataFrame(changes)
    return flagged_df, changes_df

def main():
    print("Loading and preparing data...")
    df, _ = load_and_prepare(INPUT_FILE)

    all_flagged = []
    all_changes = []
    for emp_id, emp_df in df.groupby("Employee ID"):
        emp_df = emp_df.sort_values("Date").reset_index(drop=True)
        prophet_df = emp_df[["Date", "FirstInHours", "Cluster"]].rename(columns={"Date": "ds", "FirstInHours": "y"})
        prophet_df = prophet_df.dropna(subset=["ds", "y"]).reset_index(drop=True)
        if len(prophet_df) < MIN_TRAIN_POINTS:
            print(f"Employee {emp_id}: not enough data ({len(prophet_df)} rows), skipping.")
            continue
        model_file = f"prophet_{emp_id}.pkl"
        model = load_or_train_model(prophet_df, model_file=model_file)
        model = rolling_retrain_if_needed(prophet_df, model, model_file=model_file)
        flagged = predict_and_flag(emp_df, prophet_df, model)
        flagged_final, changes_df = detect_permanent_changes(flagged)
        all_flagged.append(flagged_final)
        if not changes_df.empty:
            all_changes.append(changes_df)

    if all_flagged:
        flagged_final = pd.concat(all_flagged, ignore_index=True)
        save_cols = [
            "Employee ID", "Employee Name", "Department", "Date", "First In", "FirstInTime", "FirstInHours",
            "Cluster", "PredHours", "PredCluster", "DeviationHours", "AnomalyFlag", "PermanentChange"
        ]
        save_cols = [c for c in save_cols if c in flagged_final.columns]
        flagged_final.to_excel(OUT_FLAGS, index=False, columns=save_cols)
        print(f"Saved per-row flags to {OUT_FLAGS}")
    else:
        print("No employees processed.")

    if all_changes:
        changes_df = pd.concat(all_changes, ignore_index=True)
        changes_df.to_excel(OUT_CHANGES, index=False)
        print(f"Saved permanent shift changes to {OUT_CHANGES}")
    else:
        print("No permanent changes detected.")

    print("Done.")

if __name__ == "__main__":
    main()
