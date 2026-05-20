# AI Attendance — Shift Flagger and Prophet Models

Lightweight tools for detecting shift changes, anomalies and building per-employee Prophet forecasts from attendance records (Excel). Useful for auditing shift switches, overtime, and sustained schedule changes.

## Key features

- Train per-employee Prophet forecasting models and save with `joblib`.
- Flag per-row anomalies vs forecast (deviations, abrupt switches, alternating patterns).
- Detect sustained (permanent) shift changes across a confirmation window.
- Clustering and pattern detection (`shifter.py`) with DBSCAN and IsolationForest.
- Utilities to generate synthetic attendance (`generator.py`) and retrain models (`retrain_models.py`).

## Files & folders

- `shift_flagger_2.0.py` — Main per-employee flagger: loads `attendance.xlsx`, trains/loads Prophet models (`prophet_{emp_id}.pkl`), predicts, flags anomalies and detects permanent changes. Outputs `shift_flags.xlsx` and `shift_changes.xlsx`.
- `generator.py` — Creates a sample `attendance.xlsx` (August 2025 synthetic data) for testing.
- `model_generator.py` — Builds per-employee Prophet models and saves them to `employee_models/` and plots to `model_plots/`.
- `retrain_models.py` — Wrapper to run `model_generator.py` and append logs to `retrain_log.txt`. Edit the Python executable path if needed.
- `shifter.py` — Alternative approach using DBSCAN + IsolationForest to identify clusters, overtime, and anomalies. Outputs `attendance_with_patterns.xlsx`.
- `holiday.py` — small helper / placeholder script used in development.

Folders:

- `employee_models/` — saved per-employee Prophet models (if produced by `model_generator.py`).
- `company_models/` — company-level models (if used).
- `models/` — example company models and cluster artifacts.
- `prophet_models/` — some saved Prophet models (example files included)
- `model_plots/`, `attendance_plots/` — visualization outputs

## Expected input format

The main scripts expect an Excel file named `attendance.xlsx` (or specify another file by editing the script). Required columns (case-sensitive):

- `Employee ID`
- `Employee Name`
- `Rate`
- `Department`
- `Address`
- `Date` (YYYY-MM-DD or Excel date)
- `First In` (time or datetime)
- `Last Out` (time or datetime)

If these columns are missing, the scripts will raise an error.

## Quick start

1. Create or provide your attendance file named `attendance.xlsx`. You can generate synthetic data for testing:

```bash
python generator.py
```

2. Train per-employee models and generate forecasts/plots:

```bash
python model_generator.py
```

This saves models into `employee_models/` and plots into `model_plots/`.

3. Run the shift flagger to produce flags and detected permanent changes:

```bash
python shift_flagger_2.0.py
```

This script will:

- Load `attendance.xlsx` and prepare per-employee training sets.
- Train or load per-employee Prophet models (`prophet_{emp_id}.pkl`).
- Predict expected `First In` hour and flag deviations.
- Save `shift_flags.xlsx` (per-row flags) and `shift_changes.xlsx` (detected sustained changes).

4. Optional: run the alternative pattern detection and clustering script:

```bash
python shifter.py
```

5. Optional automated retraining (edit path):

```bash
python retrain_models.py
```

Note: `retrain_models.py` currently invokes a hard-coded Python interpreter; update `C:/Python313/python.exe` to your environment or run the script with your preferred `python` command.

## Dependencies

Suggested Python packages (install in a virtualenv):

```bash
python -m venv .venv
source .venv/Scripts/activate   # on Windows use `.venv\Scripts\activate`
python -m pip install --upgrade pip
python -m pip install pandas numpy prophet joblib scikit-learn matplotlib openpyxl
```

If `prophet` installation fails, consult package docs — on some systems `prophet` may require a C++ toolchain or `pystan` backend. Alternatively try `pip install prophet` or `pip install prophet==1.1.1` matching your Python version.

## Configuration knobs (quick reference)

Edit constants at the top of `shift_flagger_2.0.py`:

- `INPUT_FILE` — input Excel filename
- `MODEL_FILE` — default company model filename (used by company-level scripts)
- `ROLLING_DAYS` — lookback for rolling retrain
- `THRESHOLD_HOURS` — base anomaly threshold in hours
- `CONFIRM_DAYS` — how many consecutive days mark a permanent change
- `MIN_TRAIN_POINTS` — minimum rows needed to train per-employee Prophet model

## Outputs and interpretation

- `shift_flags.xlsx` — per-row predictions with `PredHours`, `PredCluster`, `DeviationHours`, `AnomalyFlag`, and `PermanentChange` indicators.
- `shift_changes.xlsx` — summary of detected sustained cluster changes per employee (date range and new cluster label).
- `employee_models/` — saved Prophet models (joblib `.pkl` files) per employee.
- `attendance_with_patterns.xlsx` — output of `shifter.py` including `ShiftType`, `Overtime`, `AnomalyFlag` and remarks.

## Troubleshooting

- "Not enough data" errors: Ensure at least `MIN_TRAIN_POINTS` rows per employee (configurable).
- Missing columns: Confirm the Excel columns match the expected list above.
- Prophet install issues: See the Prophet project docs for platform-specific steps.

## Contributing / Next steps

- Add a `requirements.txt` and GitHub Actions workflow for CI tests and scheduled retraining.
- Parameterize input/output paths via CLI args or a small config file (YAML/JSON).
- Add unit tests for data preprocessing helpers and model training.

## License

MIT — feel free to reuse and adapt.

---

If you'd like, I can also:

- Generate a `requirements.txt` with pinned versions.
- Add CLI flags to the scripts for input/output paths.
- Create a small GitHub Actions workflow to run periodic retraining.

Tell me which of the above you'd like me to do next.
