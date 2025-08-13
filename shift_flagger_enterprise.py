"""
shift_flagger_enterprise.py

Cluster-based, multi-company shift flagging pipeline.

Usage:
  - Put your attendance xlsx files per company or a column 'Company ID' in the master file.
  - Run: python shift_flagger_enterprise.py
  - Models and mappings saved under ./models/{company_id}/
"""

import os
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from prophet import Prophet
import joblib

# ===================== CONFIG =====================
INPUT_FILE = "attendance.xlsx"         # must contain: Employee ID, Date, First In, (optional Company ID)
OUTPUT_DIR = Path("models")            # models/{company_id}/cluster_{i}.joblib and mapping.csv
ROLLING_DAYS = 90                      # retrain using last N days
CLUSTERS_PER_COMPANY = 20              # K for KMeans (tune)
MIN_ROWS_TO_CLUSTER = 30               # need at least this many rows overall per company
THRESHOLD_HOURS = 1.0                  # deviation > this is anomaly
CONFIRM_DAYS = 5                       # consecutive days to accept permanent change
RANDOM_STATE = 42
# =================================================

# ---------- Helpers ----------
def parse_time(val):
    """Return fractional hours (0-24) from various time formats, or np.nan."""
    if pd.isna(val):
        return np.nan
    try:
        ts = pd.to_datetime(val, errors="coerce")
        if pd.isna(ts):
            return np.nan
        return ts.hour + ts.minute / 60.0 + ts.second / 3600.0
    except Exception:
        return np.nan

def assign_cluster_by_hour(hour):
    """Map predicted hour to cluster label name (optional utility)."""
    # You may map to named shift buckets instead of cluster index if needed.
    return hour

# ---------- Feature engineering ----------
def build_employee_features(comp_df):
    """
    Build features per employee, including mean hours and day-of-week stats.
    comp_df: DataFrame with at least ['Employee ID', 'datetime', 'hour']
    """
    # --- Step 1: Basic aggregate stats per employee ---
    agg = comp_df.groupby('Employee ID')['hour'].agg(
        mean_hour='mean',
        std_hour='std',
        min_hour='min',
        max_hour='max'
    ).reset_index()

    # --- Step 2: Day-of-week pivot table ---
    comp_df['day_of_week'] = comp_df['Date'].dt.dayofweek
    dow_pivot = comp_df.pivot_table(
        index='Employee ID',
        columns='day_of_week',
        values='hour',
        aggfunc='mean'
    ).reset_index()

    # Rename day-of-week columns to readable names (optional)
    dow_pivot.columns = ['Employee ID'] + [f'DOW_{c}' for c in dow_pivot.columns if c != 'Employee ID']

    # --- Step 3: Merge and fill NaNs per row with mean_hour ---
    feat = agg.merge(dow_pivot, on='Employee ID', how='left')

    # Fill missing DOW values for each employee with their mean_hour
    dow_cols = [c for c in feat.columns if c.startswith('DOW_')]
    for col in dow_cols:
        feat[col] = feat[col].fillna(feat['mean_hour'])

    return feat

# ---------- Clustering ----------
def cluster_employees(feat_df, k=CLUSTERS_PER_COMPANY):
    """Standardize features and run KMeans. Returns cluster assignments (employee_id -> cluster)."""
    X = feat_df.drop(columns=['Employee ID']).fillna(0).values
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    k = min(k, max(1, Xs.shape[0]//2))  # avoid k > rows
    km = KMeans(n_clusters=k, random_state=RANDOM_STATE)
    labels = km.fit_predict(Xs)
    mapping = pd.DataFrame({'Employee ID': feat_df['Employee ID'], 'cluster': labels})
    return mapping, km, scaler

# ---------- Train cluster Prophet models ----------
def train_cluster_models(company_df, mapping_df, company_id, out_dir=OUTPUT_DIR, rolling_days=ROLLING_DAYS):
    """
    company_df: attendance rows for given company (Date normalized, FirstInHours numeric)
    mapping_df: employee->cluster
    Saves cluster models under out_dir/company_id/cluster_{i}.joblib
    """
    model_dir = out_dir / str(company_id)
    model_dir.mkdir(parents=True, exist_ok=True)
    # Attach cluster to each row
    rows = company_df.merge(mapping_df, on='Employee ID', how='left')
    clusters = rows['cluster'].unique()
    saved_models = {}
    latest_date = rows['Date'].max()
    cutoff = latest_date - timedelta(days=rolling_days)

    for c in clusters:
        cluster_rows = rows[rows['cluster'] == c].copy()
        # Use rolling window data only
        recent = cluster_rows[cluster_rows['Date'] >= cutoff]
        if recent.shape[0] < 10:
            # fallback to all cluster rows if too few in recent window
            recent = cluster_rows
        if recent.shape[0] < 8:
            print(f"cluster {c}: not enough rows ({recent.shape[0]}). Skipping model training.")
            continue
        prophet_df = recent[['Date', 'FirstInHours']].rename(columns={'Date': 'ds', 'FirstInHours': 'y'})
        m = Prophet(daily_seasonality=True, weekly_seasonality=True)
        try:
            m.fit(prophet_df)
            model_path = model_dir / f"cluster_{c}.joblib"
            joblib.dump({'model': m}, model_path)
            saved_models[c] = str(model_path)
            print(f"Saved model for company {company_id} cluster {c} -> {model_path} (rows={len(prophet_df)})")
        except Exception as e:
            print(f"Failed training cluster {c}: {e}")
    # Save mapping
    mapping_df.to_csv(model_dir / "employee_cluster_mapping.csv", index=False)
    # Optionally save scaler/km if you want to reuse clustering
    return saved_models

# ---------- Load cluster models ----------
def load_cluster_models(company_id, out_dir=OUTPUT_DIR):
    model_dir = out_dir / str(company_id)
    if not model_dir.exists():
        raise FileNotFoundError(f"No models found for company {company_id} in {model_dir}")
    # models are cluster_{i}.joblib
    models = {}
    for p in model_dir.glob("cluster_*.joblib"):
        cluster_id = int(p.stem.split("_")[1])
        obj = joblib.load(p)
        models[cluster_id] = obj['model']
    mapping = pd.read_csv(model_dir / "employee_cluster_mapping.csv")
    return models, mapping

# ---------- Predict & flag ----------
def predict_and_flag_rows(rows_df, cluster_models, mapping_df):
    """
    rows_df: rows to evaluate (Employee ID, Date, FirstInHours)
    mapping_df: employee->cluster
    cluster_models: dict cluster->Prophet model
    Returns rows_df with PredHours, DeviationHours, AnomalyFlag
    """
    rows = rows_df.copy()
    rows = rows.merge(mapping_df, on='Employee ID', how='left')
    rows['PredHours'] = np.nan
    rows['DeviationHours'] = np.nan
    rows['AnomalyFlag'] = False

    # Group by date+cluster to batch-predict
    for (cluster_id, date), sub in rows.groupby(['cluster', 'Date']):
        if pd.isna(cluster_id):
            continue
        model = cluster_models.get(int(cluster_id))
        if model is None:
            continue
        future = pd.DataFrame({'ds': sub['Date'].unique()})
        forecast = model.predict(future)
        # merge predicted yhat back (same date rows share preds)
        preds_map = dict(zip(forecast['ds'].dt.normalize(), forecast['yhat']))
        for idx in sub.index:
            d = rows.at[idx, 'Date']
            # normalize date to midnight for key
            ph = preds_map.get(pd.to_datetime(d).normalize(), np.nan)
            rows.at[idx, 'PredHours'] = ph
            rows.at[idx, 'DeviationHours'] = abs(ph - rows.at[idx, 'FirstInHours']) if not np.isnan(ph) else np.nan
            rows.at[idx, 'AnomalyFlag'] = (not np.isnan(ph)) and (rows.at[idx, 'DeviationHours'] > THRESHOLD_HOURS)
    return rows

# ================== Orchestration ==================
def run_pipeline_master(input_file=INPUT_FILE, out_dir=OUTPUT_DIR, clusters_k=CLUSTERS_PER_COMPANY):
    df = pd.read_excel(input_file, engine='openpyxl')
    if 'Company ID' not in df.columns:
        # assume single company, set default company id
        df['Company ID'] = 'company_1'

    # normalize date and compute FirstInHours
    df['Date'] = pd.to_datetime(df['Date'], errors='coerce').dt.normalize()
    df['FirstInHours'] = df['First In'].apply(parse_time)
    # drop rows without times
    df = df.dropna(subset=['Date', 'FirstInHours'])

    companies = df['Company ID'].unique()
    all_results = []

    for comp in companies:
        comp_df = df[df['Company ID'] == comp].copy()
        if comp_df.shape[0] < MIN_ROWS_TO_CLUSTER:
            print(f"Company {comp}: not enough rows ({comp_df.shape[0]}) to build cluster models. Skipping.")
            continue

        # build employee features and cluster
        comp_df['hour'] = comp_df['FirstInHours']
        feat = build_employee_features(comp_df)
        mapping, km, scaler = cluster_employees(feat, k=clusters_k)

        # train cluster models for this company
        saved = train_cluster_models(comp_df, mapping, company_id=comp, out_dir=out_dir, rolling_days=ROLLING_DAYS)

        # load models back
        models, mapping_loaded = load_cluster_models(comp, out_dir=out_dir)

        # Predict & flag on the company's rows
        flagged_rows = predict_and_flag_rows(comp_df[['Employee ID', 'Date', 'FirstInHours']].copy(), models, mapping_loaded)
        flagged_rows['Company ID'] = comp
        all_results.append(flagged_rows)

    if all_results:
        all_df = pd.concat(all_results, ignore_index=True)
        all_df.to_excel("all_companies_shift_flags.xlsx", index=False)
        print("Saved all_companies_shift_flags.xlsx")
    else:
        print("No companies processed.")

# ================ If run as script ================
if __name__ == "__main__":
    run_pipeline_master()
